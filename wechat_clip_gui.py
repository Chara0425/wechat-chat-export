#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信聊天记录导出（剪贴板收集，GUI 版）

流程：先填聊天对象的名字 -> 点「开始收集」-> 切到微信，对着这个聊天一批批
「多选 -> 复制」-> 脚本自动解析、去重、写进 txt -> 点「停止并保存」。

输出：和本程序（exe）同目录下的「聊天记录导出」文件夹。
文件名：名字-导出时刻，例如  张三-20261205-143022.txt （用时间戳防重名）。

打包：python -m PyInstaller --onefile --windowed --name 微信聊天导出 wechat_clip_gui.py
"""
import os
import re
import sys
import tkinter as tk
from tkinter import font as tkfont
from datetime import datetime

# ---------------- Claude 暖色调 ----------------
BG       = "#F4EFE6"   # 米白背景
CARD     = "#FBF8F2"   # 卡片面
ACCENT   = "#D97757"   # Claude 橙
ACCENT_D = "#C2673F"   # 橙 hover
ACCENT_X = "#E6C3B2"   # 橙 禁用
INK      = "#2B2A26"   # 主文字
SUB      = "#8A8276"   # 次文字
LINE     = "#E7DFD1"   # 描边
OKGREEN  = "#4E7A54"   # 计数高亮
STOPRED  = "#B5543F"   # 停止按钮

FONT_NAME = "Microsoft YaHei UI"

# ============== 复制内容解析（与 clip_collect.py 同源）==============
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
    return s


def parse_blocks(text):
    lines = text.replace("\r\n", "\n").split("\n")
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
        content = "\n".join(lines[h + 2:end]).strip("\n").rstrip()
        msgs.append((sender, t, content))
    return msgs


def fmt_msg(m):
    sender, t, content = m
    if "\n" in content:
        return f"[{t}] {sender}:\n{content}"
    return f"[{t}] {sender}: {content}"


def overlap_merge(acc, new, max_overlap=500):
    if not acc:
        return new
    if not new:
        return []
    kmax = min(len(acc), len(new), max_overlap)
    for k in range(kmax, 0, -1):
        if acc[-k:] == new[:k]:
            return new[k:]
    n = len(new)
    if n <= len(acc):
        for i in range(len(acc) - n + 1):
            if acc[i:i + n] == new:
                return []
    return new


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def out_dir():
    return os.path.join(app_dir(), "聊天记录导出")


def make_out_path(name):
    safe = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", (name or "").strip()).strip(". ") or "未命名"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = out_dir()
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"{safe}-{stamp}.txt")
    k = 2
    while os.path.exists(p):
        p = os.path.join(d, f"{safe}-{stamp}-{k}.txt")
        k += 1
    return p


# ============== 圆角按钮 ==============
class RoundButton(tk.Canvas):
    def __init__(self, master, text, command, bg=ACCENT, hover=ACCENT_D,
                 fg="#FFFFFF", width=180, height=44, radius=12, font=None):
        super().__init__(master, width=width, height=height, bg=master["bg"],
                         highlightthickness=0, bd=0, cursor="hand2")
        self._bg, self._hover, self._fg = bg, hover, fg
        self._cmd = command
        self._enabled = True
        self._bw, self._bh, self._r = width, height, radius
        self._font = font or (FONT_NAME, 12, "bold")
        self._text = text
        self._draw(bg)
        self.bind("<Enter>", lambda e: self._enabled and self._draw(self._hover))
        self.bind("<Leave>", lambda e: self._enabled and self._draw(self._bg))
        self.bind("<Button-1>", self._click)

    def _round(self, x1, y1, x2, y2, r, color):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, fill=color, outline=color)

    def _draw(self, color):
        self.delete("all")
        self._round(1, 1, self._bw - 1, self._bh - 1, self._r, color)
        self.create_text(self._bw / 2, self._bh / 2, text=self._text,
                         fill=self._fg, font=self._font)

    def _click(self, _e):
        if self._enabled and self._cmd:
            self._cmd()

    def config_state(self, enabled):
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw(self._bg if enabled else ACCENT_X)

    def set(self, text=None, bg=None, hover=None):
        if text is not None:
            self._text = text
        if bg is not None:
            self._bg = bg
        if hover is not None:
            self._hover = hover
        self._draw(self._bg if self._enabled else ACCENT_X)


# ============== 主界面 ==============
class App:
    def __init__(self, root):
        self.root = root
        self.running = False
        self.acc = []
        self.last_raw = None
        self.batches = 0
        self.out_path = None
        self._after = None

        root.title("微信聊天记录导出")
        root.configure(bg=BG)
        root.geometry("560x640")
        root.minsize(520, 580)
        try:
            root.tk.call("tk", "scaling", 1.25)
        except Exception:
            pass

        pad = 28
        # ---- 顶部标题 ----
        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=pad, pady=(26, 6))
        tk.Label(head, text="微信聊天记录导出", bg=BG, fg=INK,
                 font=(FONT_NAME, 20, "bold")).pack(anchor="w")
        tk.Label(head, text="多选 → 复制，自动收集成带时间和发送人的 txt",
                 bg=BG, fg=SUB, font=(FONT_NAME, 10)).pack(anchor="w", pady=(2, 0))

        # ---- 名字卡片 ----
        card = tk.Frame(root, bg=CARD, highlightbackground=LINE,
                        highlightthickness=1, bd=0)
        card.pack(fill="x", padx=pad, pady=(16, 0))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="x", padx=18, pady=16)
        tk.Label(inner, text="① 先填聊天对象的名字", bg=CARD, fg=INK,
                 font=(FONT_NAME, 11, "bold")).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_var.trace_add("write", lambda *a: self._refresh_start())
        ent_wrap = tk.Frame(inner, bg="#FFFFFF", highlightbackground=LINE,
                            highlightthickness=1, bd=0)
        ent_wrap.pack(fill="x", pady=(10, 0))
        self.entry = tk.Entry(ent_wrap, textvariable=self.name_var, bd=0,
                              bg="#FFFFFF", fg=INK, font=(FONT_NAME, 13),
                              insertbackground=ACCENT, relief="flat")
        self.entry.pack(fill="x", ipady=8, padx=12)
        tk.Label(inner, text="文件名将是：名字-导出时刻.txt（时间戳防重名）",
                 bg=CARD, fg=SUB, font=(FONT_NAME, 9)).pack(anchor="w", pady=(8, 0))

        # ---- 开始/停止按钮 ----
        btn_row = tk.Frame(root, bg=BG)
        btn_row.pack(fill="x", padx=pad, pady=(18, 0))
        self.start_btn = RoundButton(btn_row, "② 开始收集", self._toggle,
                                     width=200, height=46)
        self.start_btn.pack(side="left")
        self.start_btn.config_state(False)
        self.state_lbl = tk.Label(btn_row, text="待命", bg=BG, fg=SUB,
                                  font=(FONT_NAME, 10))
        self.state_lbl.pack(side="left", padx=14)

        # ---- 计数 ----
        stat = tk.Frame(root, bg=BG)
        stat.pack(fill="x", padx=pad, pady=(16, 0))
        self.count_lbl = tk.Label(stat, text="0", bg=BG, fg=ACCENT,
                                  font=(FONT_NAME, 32, "bold"))
        self.count_lbl.pack(side="left")
        tk.Label(stat, text="条消息", bg=BG, fg=SUB,
                 font=(FONT_NAME, 11)).pack(side="left", padx=(8, 0), pady=(16, 0))
        self.batch_lbl = tk.Label(stat, text="", bg=BG, fg=SUB,
                                  font=(FONT_NAME, 10))
        self.batch_lbl.pack(side="right", pady=(20, 0))

        # ---- 日志 ----
        logwrap = tk.Frame(root, bg=CARD, highlightbackground=LINE,
                           highlightthickness=1, bd=0)
        logwrap.pack(fill="both", expand=True, padx=pad, pady=(14, 8))
        self.log = tk.Text(logwrap, bg=CARD, fg=INK, bd=0, relief="flat",
                           font=(FONT_NAME, 10), wrap="word", height=8,
                           padx=14, pady=12, state="disabled",
                           highlightthickness=0, spacing1=1, spacing3=2)
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("muted", foreground=SUB)
        self.log.tag_configure("ok", foreground=OKGREEN)
        self.log.tag_configure("warn", foreground=STOPRED)

        # ---- 底部提示 ----
        tk.Label(root, text="收集中：切到微信，一批批「多选 → 复制」，每批可和上批重叠几条自动去重。",
                 bg=BG, fg=SUB, font=(FONT_NAME, 9), wraplength=520,
                 justify="left").pack(fill="x", padx=pad, pady=(0, 18))

        self._log("填好名字后点「开始收集」。", "muted")
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- 行为 ----------
    def _refresh_start(self):
        if not self.running:
            self.start_btn.config_state(bool(self.name_var.get().strip()))

    def _log(self, text, tag="muted"):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _toggle(self):
        if self.running:
            self._stop()
        else:
            self._start()

    def _start(self):
        name = self.name_var.get().strip()
        if not name:
            return
        self.out_path = make_out_path(name)
        try:
            open(self.out_path, "w", encoding="utf-8").close()
        except Exception as e:
            self._log(f"建文件失败：{e}", "warn")
            return
        self.acc, self.last_raw, self.batches = [], self._clip(), 0  # 开始前剪贴板里的旧内容不算
        self.running = True
        self.entry.configure(state="disabled")
        self.start_btn.set("③ 停止并保存", bg=STOPRED, hover="#9E4836")
        self.start_btn.config_state(True)
        self.state_lbl.configure(text="收集中…", fg=OKGREEN)
        self.count_lbl.configure(text="0")
        self.batch_lbl.configure(text="")
        self._log(f"开始收集 → {self.out_path}", "ok")
        self._log("开始前剪贴板里已有的内容不算，只收现在起新复制的。", "muted")
        self._poll()

    def _stop(self):
        self.running = False
        if self._after:
            self.root.after_cancel(self._after)
            self._after = None
        self.entry.configure(state="normal")
        self.start_btn.set("② 开始收集", bg=ACCENT, hover=ACCENT_D)
        self._refresh_start()
        self.state_lbl.configure(text="已保存", fg=SUB)
        self._log(f"结束：共 {self.batches} 批，{len(self.acc)} 条 → {self.out_path}", "ok")

    def _clip(self):
        try:
            return self.root.clipboard_get()
        except Exception:
            return None

    def _poll(self):
        if not self.running:
            return
        txt = self._clip()
        if txt and txt != self.last_raw:
            self.last_raw = txt
            new = parse_blocks(txt)
            if not new:
                self._log("这批没解析出消息（可能是图片/文件）。", "warn")
            else:
                add = overlap_merge(self.acc, new)
                if add:
                    self.acc.extend(add)
                    try:
                        with open(self.out_path, "a", encoding="utf-8") as f:
                            f.write("\n".join(fmt_msg(m) for m in add) + "\n")
                    except Exception as e:
                        self._log(f"写文件失败：{e}", "warn")
                    self.batches += 1
                    self.count_lbl.configure(text=str(len(self.acc)))
                    self.batch_lbl.configure(text=f"第 {self.batches} 批")
                    self._log(f"＋ 第{self.batches}批：新增 {len(add)} 条（累计 {len(self.acc)}）", "ok")
                else:
                    self._log("与已有内容重复，跳过。", "muted")
        self._after = self.root.after(400, self._poll)

    def _on_close(self):
        if self.running:
            self._stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        # 让 Windows 下字体更清晰
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App(root)
    if "--smoke" in sys.argv:
        root.update()
        root.destroy()
        print("smoke OK")
        return
    root.mainloop()


if __name__ == "__main__":
    main()
