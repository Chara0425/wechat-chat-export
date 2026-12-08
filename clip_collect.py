#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信聊天记录收集器（靠微信自带「多选 -> 复制」，不碰数据库/密钥）。

你在微信里一批批「多选 -> 复制」，这个脚本盯着剪贴板，每来一批就解析成
一条条消息，追加进 txt，并自动去掉相邻批次的重叠。每条输出成：
    [2026-12-04 18:34] 发送人: 内容

微信复制出来的原始格式（每条）：
    发送人
    2026年12月04日 18:34        ← 也可能是「昨天 18:34」「星期三 09:12」「18:34」
    内容（可多行）
    （空行分隔下一条）

用法：
  python clip_collect.py 张三.txt
  # 切到微信，对着某个聊天：多选 -> 复制，往上翻再多选 -> 复制……
  # 每批可以和上一批故意重叠几条，脚本会去重。结束按 Ctrl+C。
  # 一个聊天用一个输出文件名。建议一个方向翻（从下往上或从上往下），顺序更稳。

  python clip_collect.py selftest   # 本地自测
"""
import re
import sys
import time

# 识别“时间行”：完整日期 / 昨天前天 / 星期几 / 纯时间
TIME_RE = re.compile(
    r"^(?:"
    r"\d{4}年\d{1,2}月\d{1,2}日 \d{1,2}:\d{2}(?::\d{2})?"
    r"|(?:昨天|前天|今天) \d{1,2}:\d{2}(?::\d{2})?"
    r"|星期[一二三四五六日天] \d{1,2}:\d{2}(?::\d{2})?"
    r"|\d{1,2}:\d{2}(?::\d{2})?"
    r")$"
)
_FULL_RE = re.compile(r"^(\d{4})年(\d{1,2})月(\d{1,2})日 (\d{1,2}):(\d{2})(?::(\d{2}))?$")


def norm_time(s):
    m = _FULL_RE.match(s)
    if m:
        y, mo, d, hh, mm, ss = m.groups()
        base = f"{y}-{int(mo):02d}-{int(d):02d} {int(hh):02d}:{mm}"
        return base + (f":{ss}" if ss else "")
    return s  # 昨天/星期几/纯时间 原样保留


def parse_blocks(text):
    """把一批复制文本拆成消息块。每块 = (发送人, 时间, 内容)。
    以“空行 + 下一行后面紧跟时间行”为边界，容忍内容里的空行。"""
    lines = text.replace("\r\n", "\n").split("\n")
    # 找所有消息头的位置 i：lines[i] 非空、lines[i+1] 是时间行、且 i==0 或 lines[i-1] 为空
    heads = []
    for i in range(len(lines) - 1):
        if lines[i].strip() and TIME_RE.match(lines[i + 1].strip()):
            if i == 0 or lines[i - 1].strip() == "":
                heads.append(i)
    msgs = []
    for idx, h in enumerate(heads):
        end = heads[idx + 1] if idx + 1 < len(heads) else len(lines)
        sender = lines[h].strip()
        t = norm_time(lines[h + 1].strip())
        content = "\n".join(lines[h + 2:end]).strip("\n")
        # 去掉块尾用于分隔的空行
        content = content.rstrip()
        msgs.append((sender, t, content))
    return msgs


def fmt_msg(m):
    sender, t, content = m
    if "\n" in content:
        return f"[{t}] {sender}:\n{content}"
    return f"[{t}] {sender}: {content}"


def overlap_merge(acc, new, max_overlap=500):
    """返回 new 去掉与 acc 尾部重叠后应追加的部分（acc[-k:] == new[:k] 的最大 k）。"""
    if not acc:
        return new
    if not new:
        return []
    kmax = min(len(acc), len(new), max_overlap)
    for k in range(kmax, 0, -1):
        if acc[-k:] == new[:k]:
            return new[k:]
    # new 整体已包含在 acc 里（完全重复批）
    n = len(new)
    if n <= len(acc):
        for i in range(len(acc) - n + 1):
            if acc[i:i + n] == new:
                return []
    return new


def _get_clip():
    import tkinter
    r = tkinter.Tk()
    r.withdraw()
    try:
        return r.clipboard_get()
    except Exception:
        return None
    finally:
        r.destroy()


def run(out_path, poll=0.4):
    import os
    d = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(d, exist_ok=True)
    acc = []            # 累计消息 (sender, time, content)
    last_raw = _get_clip()  # 开始前剪贴板里的旧内容不算
    batches = 0
    print(f"[*] 开始收集 -> {os.path.abspath(out_path)}")
    print("[*] 切到微信，对着聊天：多选 -> 复制，重复（每批可和上批重叠几条，自动去重）。Ctrl+C 结束。")
    print("[*] 开始前剪贴板里已有的内容不算，只收现在起新复制的。")
    open(out_path, "w", encoding="utf-8").close()
    try:
        while True:
            txt = _get_clip()
            if txt and txt != last_raw:
                last_raw = txt
                new = parse_blocks(txt)
                if not new:
                    print(f"[?] 这批没解析出消息（{len(txt)} 字符）——可能复制的是图片/文件，或格式不同")
                else:
                    add = overlap_merge(acc, new)
                    if add:
                        acc.extend(add)
                        with open(out_path, "a", encoding="utf-8") as f:
                            f.write("\n".join(fmt_msg(m) for m in add) + "\n")
                        batches += 1
                        print(f"[+] 第{batches}批：新增 {len(add)} 条（累计 {len(acc)} 条）")
                    else:
                        print("[=] 与已有内容重复，跳过")
            time.sleep(poll)
    except KeyboardInterrupt:
        print(f"\n[*] 结束。共 {batches} 批，{len(acc)} 条消息 -> {out_path}")


# ----------------------------------------------------------------------
def _selftest():
    sample = ("张三\n2026年12月04日 18:34\n你好\n\n"
              "张三\n2026年12月04日 18:34\n在吗")
    msgs = parse_blocks(sample)
    assert msgs == [
        ("张三", "2026-12-04 18:34", "你好"),
        ("张三", "2026-12-04 18:34", "在吗"),
    ], msgs
    assert fmt_msg(msgs[0]) == "[2026-12-04 18:34] 张三: 你好"
    print("parse_blocks / fmt_msg ✓")

    # 多行内容 + 相对时间
    s2 = "张三\n昨天 09:12\n第一行\n第二行\n\n李四\n10:05\nok"
    m2 = parse_blocks(s2)
    assert m2 == [("张三", "昨天 09:12", "第一行\n第二行"), ("李四", "10:05", "ok")], m2
    assert fmt_msg(m2[0]) == "[昨天 09:12] 张三:\n第一行\n第二行"
    print("多行/相对时间 ✓")

    # 重叠去重：第二批前两条和第一批后两条重合
    b1 = parse_blocks("A\n10:00\n1\n\nB\n10:01\n2\n\nC\n10:02\n3")
    b2 = parse_blocks("B\n10:01\n2\n\nC\n10:02\n3\n\nD\n10:03\n4")
    add = overlap_merge(b1, b2)
    assert add == [("D", "10:03", "4")], add
    print("重叠去重 ✓")

    # 完全重复批
    assert overlap_merge(b1, parse_blocks("B\n10:01\n2")) == []
    # 无重叠
    assert overlap_merge(b1, parse_blocks("Z\n11:00\nz")) == [("Z", "11:00", "z")]
    print("完全重复 / 无重叠 ✓")
    print("全部自测通过 ✓")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "selftest":
        _selftest()
    elif len(sys.argv) == 2:
        run(sys.argv[1])
    else:
        print("用法: python clip_collect.py 输出文件.txt   |   python clip_collect.py selftest")
        sys.exit(2)
