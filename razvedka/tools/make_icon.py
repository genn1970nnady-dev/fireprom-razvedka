#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Иконка приложения для Android (все плотности) — рисуется кодом, без внешних ассетов."""
import os
from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobile", "res")
DENS = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
INK = (23, 26, 29, 255)        # --ink
RED = (214, 43, 31, 255)       # --red
AMBER = (169, 112, 26, 255)    # --amber
LIGHT = (242, 240, 235, 255)   # --bg
S = 512                         # рисуем в 512 и уменьшаем


def draw_icon() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=112, fill=INK)

    # «дверь» — символ отрасли: светлый проём с красной створкой
    d.rounded_rectangle([96, 96, 300, 400], radius=16, fill=LIGHT)
    d.rounded_rectangle([96, 96, 300, 400], radius=16, outline=RED, width=12)
    d.rounded_rectangle([130, 130, 266, 366], radius=8, fill=RED)
    d.rounded_rectangle([144, 146, 252, 244], radius=4, fill=(168, 29, 20, 255))
    d.ellipse([236, 276, 258, 298], fill=LIGHT)
    # «мониторинг»: три столбика-показателя справа
    for i, (h, col) in enumerate([(60, AMBER), (96, AMBER), (136, RED)]):
        x = 330 + i * 50
        d.rounded_rectangle([x, 400 - h, x + 34, 400], radius=6, fill=col)
    d.rounded_rectangle([318, 400, 470, 414], radius=7, fill=LIGHT)
    return img


def main() -> None:
    base = draw_icon()
    for name, size in DENS.items():
        d = os.path.join(OUT, f"mipmap-{name}")
        os.makedirs(d, exist_ok=True)
        base.resize((size, size), Image.LANCZOS).save(os.path.join(d, "ic_launcher.png"))
        print(f"mipmap-{name}/ic_launcher.png  {size}×{size}")
    os.makedirs(os.path.join(OUT, "drawable"), exist_ok=True)
    base.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "drawable", "logo.png"))
    from pathlib import Path as _P
_HERE = _P(__file__).resolve().parent
_OUT = _HERE.parent / "mobile" / "icon-preview.png"
_OUT.parent.mkdir(parents=True, exist_ok=True)
base.resize((512, 512), Image.LANCZOS).save(str(_OUT))
    print("icon-preview.png (512)")


if __name__ == "__main__":
    main()
