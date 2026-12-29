"""离线验证：在 data/ 的标注截图上跑检测器，并做扰动压力测试。

  python tools/validate.py            # 只跑 data/
  python tools/validate.py --stress   # 追加亮度/模糊/JPEG/噪声/缩放扰动测试
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.detector import PromptDetector  # noqa: E402


def run_one(det, img, label_yes):
    t0 = time.perf_counter()
    d = det.detect(img)
    ms = (time.perf_counter() - t0) * 1000
    ok = d.hit == label_yes
    return ok, d, ms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data"))
    ap.add_argument("--templates", default=os.path.join(ROOT, "templates"))
    ap.add_argument("--stress", action="store_true")
    args = ap.parse_args()

    det = PromptDetector(templates_dir=args.templates)
    files = sorted(glob.glob(os.path.join(args.data, "*.*")))
    files = [f for f in files if f.lower().endswith((".jpg", ".jpeg", ".png", ".bmp"))]
    if not files:
        raise SystemExit("data/ 下没有图片")

    print(f"{'file':<28}{'size':<12}{'label':<6}{'hit':<6}{'key':>7}{'text':>7}{'mask':>7}{'scale':>7}{'ms':>8}  result")
    n_ok = 0
    for f in files:
        name = os.path.basename(f)
        label_yes = name.lower().startswith("yes")
        img = cv2.imread(f)
        ok, d, ms = run_one(det, img, label_yes)
        n_ok += ok
        print(f"{name:<28}{img.shape[1]}x{img.shape[0]:<7}{'yes' if label_yes else 'no':<6}"
              f"{'YES' if d.hit else 'no':<6}{d.key_score:>7.3f}{d.text_score:>7.3f}{d.masked_score:>7.3f}"
              f"{d.scale:>7.3f}{ms:>8.1f}  {'PASS' if ok else 'FAIL'}")
    print(f"\naccuracy: {n_ok}/{len(files)}")

    if args.stress:
        print("\n--- stress tests (base: yes1 / no1 / no3) ---")
        yes = cv2.cvtColor(cv2.imread(os.path.join(args.data, "yes1.jpg")), cv2.COLOR_BGR2GRAY)
        no1 = cv2.cvtColor(cv2.imread(os.path.join(args.data, "no1.jpg")), cv2.COLOR_BGR2GRAY)
        no3 = cv2.cvtColor(cv2.imread(os.path.join(args.data, "no3.jpg")), cv2.COLOR_BGR2GRAY)
        rng = np.random.default_rng(0)

        def jpeg(g, q):
            enc = cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, q])[1]
            return cv2.imdecode(enc, 0)

        def cases(g):
            out = {"orig": g}
            out["bright+15%"] = cv2.convertScaleAbs(g, alpha=1.15, beta=8)
            out["dark-20%"] = cv2.convertScaleAbs(g, alpha=0.80, beta=0)
            out["gamma0.8"] = (255 * (g / 255.0) ** 0.8).astype(np.uint8)
            out["gamma1.25"] = (255 * (g / 255.0) ** 1.25).astype(np.uint8)
            out["blur0.6"] = cv2.GaussianBlur(g, (0, 0), 0.6)
            out["blur1.0"] = cv2.GaussianBlur(g, (0, 0), 1.0)
            out["blur1.5"] = cv2.GaussianBlur(g, (0, 0), 1.5)
            out["jpeg30"] = jpeg(g, 30)
            out["noise8"] = np.clip(g.astype(np.int16) + rng.normal(0, 8, g.shape).astype(np.int16), 0, 255).astype(np.uint8)
            for sc in (0.5, 0.5625, 0.75, 0.9, 1.1):
                out[f"resize{sc}"] = cv2.resize(g, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
            out["resize0.5625+jpeg60"] = jpeg(out["resize0.5625"], 60)
            return out

        total = good = 0
        for tag, base, expect in (("POS", yes, True), ("NEG", no1, False), ("NEG", no3, False)):
            for name, img in cases(base).items():
                d = det.detect(img)
                ok = d.hit == expect
                total += 1
                good += ok
                if not ok:
                    print(f"  FAIL {tag} {name:<20} hit={d.hit} key={d.key_score:.3f} text={d.text_score:.3f} masked={d.masked_score:.3f} scale={d.scale:.3f}")
        print(f"stress passed: {good}/{total}")

    print("RESULT:", "ALL PASS" if n_ok == len(files) else "HAS FAILURES")


if __name__ == "__main__":
    main()
