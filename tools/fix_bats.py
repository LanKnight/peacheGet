"""一次性工具：把仓库里的 .bat 转成 CRLF 行尾并生成 assets/app.ico。

背景：Write 工具产出的文本是 LF 行尾，cmd.exe 解析带 if(...) 的 LF 批处理会出错，
表现为双击 bat 后窗口一闪而过、界面打不开。改动 bat 后跑一次本脚本即可：
    python tools/fix_bats.py
"""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fix_bats():
    for name in ("run_gui.bat",):
        p = os.path.join(ROOT, name)
        if not os.path.exists(p):
            continue
        text = open(p, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with open(p, "wb") as f:
            f.write(text)
        print(name, "CRLF ok, bytes", len(text))


def make_icon():
    from PIL import Image, ImageDraw, ImageFont

    out = os.path.join(ROOT, "assets")
    os.makedirs(out, exist_ok=True)
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((14, 14, 242, 242), radius=58, fill=(47, 191, 113, 255))
    font = None
    for fn in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if os.path.exists(fn):
            font = ImageFont.truetype(fn, 150)
            break
    if font is not None:
        bb = d.textbbox((0, 0), "F", font=font)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((256 - w) / 2 - bb[0], (256 - h) / 2 - bb[1] - 6), "F", font=font, fill=(7, 19, 12, 255))
    path = os.path.join(out, "app.ico")
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon ok:", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    fix_bats()
    make_icon()
