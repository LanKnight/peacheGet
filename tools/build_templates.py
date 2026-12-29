"""从标注截图重建 templates/：键帽模板、提示文案模板（点击采集 / 采集）与 meta.json。

模板坐标以 2560x1600 参考分辨率为准；其它分辨率由 detector 按比例缩放。
如果以后游戏 UI 改动（字体/布局变化）或出现新文案，用新的正样本重新跑本脚本即可；
新增文案可在 meta.json 的 texts 列表里加一项（name / file / offset）。

用法:
  python tools/build_templates.py --image data/yes1.jpg \
      --key 1486 861 1524 899 --text 1542 862 1649 899
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def character_groups(text_t: np.ndarray, mask_th: int):
    """按亮笔画列投影把文字模板切成若干字的 (起始列, 结束列)。"""
    cols = np.where((text_t >= mask_th).any(axis=0))[0]
    groups = []
    s = p = int(cols[0])
    for c in cols[1:]:
        c = int(c)
        if c - p > 2:
            groups.append((s, p))
            s = c
        p = c
    groups.append((s, p))
    return groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=os.path.join(ROOT, "data", "yes1.jpg"))
    ap.add_argument("--key", nargs=4, type=int, default=[1486, 861, 1524, 899],
                    help="F 键帽模板框 x0 y0 x1 y1")
    ap.add_argument("--text", nargs=4, type=int, default=[1542, 862, 1649, 899],
                    help="『点击采集』文字模板框 x0 y0 x1 y1")
    ap.add_argument("--out", default=os.path.join(ROOT, "templates"))
    ap.add_argument("--mask-th", type=int, default=170, help="文字白色笔画掩码阈值")
    args = ap.parse_args()

    img = cv2.imread(args.image)
    if img is None:
        raise SystemExit(f"读不到图片: {args.image}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape

    kx0, ky0, kx1, ky1 = args.key
    tx0, ty0, tx1, ty1 = args.text
    key_t = gray[ky0:ky1, kx0:kx1].copy()
    text_t = gray[ty0:ty1, tx0:tx1].copy()

    # 由「点击采集」模板派生长度 2 字的「采集」模板：取后两个字（第 3、4 组字形），
    # 左侧补 3 列面板底色，使其与原模板左对齐（同一 offset），对应 "F 采集" 提示。
    groups = character_groups(text_t, args.mask_th)
    if len(groups) != 4:
        raise SystemExit(f"『点击采集』模板应切出 4 个字，实际 {len(groups)} 组: {groups}")
    pad = 3
    s2 = groups[2][0]  # 「采」字起始列
    collect_t = np.hstack([text_t[:, :pad], text_t[:, s2:]]).copy()

    os.makedirs(args.out, exist_ok=True)
    cv2.imwrite(os.path.join(args.out, "keycap.png"), key_t)
    cv2.imwrite(os.path.join(args.out, "text.png"), text_t)
    cv2.imwrite(os.path.join(args.out, "text_collect.png"), collect_t)

    offset = [tx0 - kx0, ty0 - ky0]
    meta = {
        "ref_size": [w, h],
        "key_box": [kx0, ky0, kx1, ky1],
        "text_box": [tx0, ty0, tx1, ty1],
        # 文字模板相对键帽模板左上角的偏移（所有文案模板共用：文案左对齐）
        "offset": offset,
        "mask_threshold": args.mask_th,
        "source_image": os.path.basename(args.image),
        # 支持的提示文案；detector 逐一校验，任一命中即算出现提示
        "texts": [
            {"name": "点击采集", "file": "text.png", "offset": offset},
            {"name": "采集", "file": "text_collect.png", "offset": offset},
        ],
        # 角色「采集中」进度条（采集状态指示）的几何配置，坐标系为 1440x810 客户区；
        # collect_text.png 为『采集中』文字模板，来自实机录像裁剪，不由本脚本生成
        "collecting": {
            "base_size": [1440, 810],
            "text_file": "collect_text.png",
            "text_xy": [690, 513],
            "text_th": 0.40,
            "min_fill": 4.0,
            "bar": {"left": 636, "y0": 546, "y1": 560, "max_fill": 112, "rows": 13},
        },
        # 左上角饱食度（黄色饥饿条）几何配置，坐标系 1440x810 客户区：
        # 条容器 x 74..148(75px 宽) y 35..48，满值 150（实测 63→31px 填充，水分条 150→满格）
        "hunger": {
            "base_size": [1440, 810],
            "bar": {"x0": 74, "y0": 35, "x1": 149, "y1": 49},
            "max_value": 150,
            "grab_pad": 5,
        },
    }
    with open(os.path.join(args.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("templates written to", args.out)
    print("keycap", key_t.shape[::-1], "text(点击采集)", text_t.shape[::-1],
          "text(采集)", collect_t.shape[::-1], "offset", offset)


if __name__ == "__main__":
    main()
