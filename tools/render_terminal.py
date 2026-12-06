#!/usr/bin/env python3
"""Render demo/demo.txt into terminal-style PNG screenshots and an animated GIF.

Needs Pillow (dev only): pip install pillow
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]
BG, FG, PROMPT, DIM, WARN, OK = "#0f1419", "#d6dde6", "#7fd962", "#7a8794", "#ff7b72", "#79c0ff"
COLS, SIZE, PAD = 104, 15, 22


def font() -> ImageFont.FreeTypeFont:
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, SIZE)
    sys.exit("no monospace font found")


def wrap(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        out += textwrap.wrap(line, COLS, subsequent_indent="    ", drop_whitespace=False) or [""]
    return out


def color(line: str) -> str:
    if line.startswith("$ "):
        return PROMPT
    if line.startswith(("kb: refused", "disagreements", "  cls-", "  chg-", "  ext-")):
        return WARN
    if line.startswith(("MOCK MODE", "cost uses")):
        return DIM
    if line.startswith(("ok:", "added", "updated", "recommendation")):
        return OK
    return FG


def render(lines: list[str], title: str) -> Image.Image:
    f = font()
    lines = wrap(lines)
    cw = f.getlength("M")
    lh = SIZE + 6
    w = int(PAD * 2 + cw * COLS)
    h = PAD * 2 + 34 + lh * len(lines)
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 30], fill="#1c232b")
    for i, c in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        d.ellipse([14 + i * 20, 9, 26 + i * 20, 21], fill=c)
    d.text((w / 2 - f.getlength(title) / 2, 7), title, font=f, fill=DIM)
    y = PAD + 30
    for line in lines:
        d.text((PAD, y), line, font=f, fill=color(line))
        y += lh
    return img


def main() -> None:
    text = (ROOT / "demo" / "demo.txt").read_text(encoding="utf-8").rstrip("\n").splitlines()
    split = next(i for i, ln in enumerate(text) if ln == "$ offload")
    kb_part, off_part = text[:split], text[split:]
    render(kb_part, "kb: shared memory for a bike shop's bot team").save(
        ROOT / "demo" / "kb.png", optimize=True
    )
    render(off_part, "offload: local model vs Grok, side by side (mock mode)").save(
        ROOT / "demo" / "offload.png", optimize=True
    )
    # Animated GIF: reveal one command block at a time, fixed canvas size.
    blocks, cur = [], []
    for ln in text:
        if ln.startswith("$ ") and cur:
            blocks.append(cur)
            cur = []
        cur.append(ln)
    blocks.append(cur)
    frames, shown = [], []
    full = render(text, "grok-bot-team-blueprint demo")
    window = 34
    for b in blocks:
        shown += b
        tail = wrap(shown)[-window:]
        frame = Image.new("RGB", (full.width, render([""] * window, "").height), BG)
        frame.paste(render(tail, "grok-bot-team-blueprint demo"), (0, 0))
        frames.append(frame.convert("P", palette=Image.ADAPTIVE, colors=32))
    durations = [1400] * (len(frames) - 1) + [5000]
    frames[0].save(
        ROOT / "demo" / "demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    print("wrote demo/kb.png, demo/offload.png, demo/demo.gif")


if __name__ == "__main__":
    main()
