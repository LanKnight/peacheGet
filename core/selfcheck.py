r"""自检：验证模板、检测器、依赖与标注样本是否正常。

用于：
  1) 开发/CI 冒烟测试（源码或打包后的 exe 都可以跑）；
  2) 用户反馈问题时快速定位环境异常。
调用：python gui.py --self-check out.json [--data-dir data]
打包后：PeachGet.exe --self-check out.json --data-dir D:\path\to\data
"""
from __future__ import annotations

import glob
import os
import platform
import sys
import time
from typing import Dict, Optional


def _check_imports() -> Dict[str, object]:
    out: Dict[str, object] = {}
    for mod in ("cv2", "numpy", "mss", "pydirectinput", "windows_capture", "PyQt6.QtCore"):
        try:
            m = __import__(mod, fromlist=["*"])
            out[mod] = getattr(m, "__version__", "ok")
        except Exception as e:  # pragma: no cover - 仅异常环境走到
            out[mod] = f"ERROR: {e}"
    return out


def _check_templates(templates_dir: str) -> Dict[str, object]:
    import cv2
    from core.detector import CollectingDetector, HungerMeter, PromptDetector

    det = PromptDetector(templates_dir)
    cd = CollectingDetector(templates_dir)
    hm = HungerMeter(templates_dir)
    return {
        "dir": templates_dir,
        "labels": [t["name"] for t in det.texts],
        "key_template": list(det.key_t.shape),
        "text_templates": {t["name"]: list(t["img"].shape) for t in det.texts},
        "collecting_enabled": bool(cd.enabled),
        "collect_text_shape": list(cd.t.shape) if cd.enabled else None,
        "hunger_enabled": bool(hm.enabled),
        "hunger_bar": [hm.x0, hm.y0, hm.x1, hm.y1] if hm.enabled else None,
        "cv2": cv2.__version__,
    }


def _check_dataset(templates_dir: str, data_dir: str) -> Dict[str, object]:
    import cv2
    from core.detector import PromptDetector

    det = PromptDetector(templates_dir)
    items = []
    ok_all = True
    files = sorted(glob.glob(os.path.join(data_dir, "*.jpg")) + glob.glob(os.path.join(data_dir, "*.png")))
    for fp in files:
        name = os.path.basename(fp).lower()
        if name.startswith("yes"):
            expect = True
        elif name.startswith("no"):
            expect = False
        else:
            continue
        img = cv2.imread(fp)
        if img is None:
            items.append({"file": os.path.basename(fp), "error": "unreadable"})
            ok_all = False
            continue
        t0 = time.perf_counter()
        d = det.detect(img)
        ms = (time.perf_counter() - t0) * 1000.0
        ok = bool(d.hit == expect)
        ok_all = ok_all and ok
        items.append({
            "file": os.path.basename(fp), "expect": expect, "hit": bool(d.hit), "ok": ok,
            "label": d.label, "key": round(d.key_score, 3), "text": round(d.text_score, 3),
            "masked": round(d.masked_score, 3), "scale": round(d.scale, 4), "ms": round(ms, 1),
        })
    return {"dir": data_dir, "images": items, "ok": ok_all and bool(items)}


def run_self_check(templates_dir: str, data_dir: Optional[str] = None) -> dict:
    from core.version import APP_NAME, APP_VERSION

    res: Dict[str, object] = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": sys.executable,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "imports": _check_imports(),
        "ok": True,
    }
    try:
        tpl = _check_templates(templates_dir)
        res["templates"] = tpl
        if not (tpl["collecting_enabled"] and tpl["hunger_enabled"] and tpl["labels"]):
            res["ok"] = False
    except Exception as e:
        res["templates_error"] = repr(e)
        res["ok"] = False

    if data_dir and os.path.isdir(data_dir):
        try:
            ds = _check_dataset(templates_dir, data_dir)
            res["dataset"] = ds
            res["ok"] = bool(res["ok"]) and bool(ds["ok"])
        except Exception as e:
            res["dataset_error"] = repr(e)
            res["ok"] = False
    for v in res["imports"].values():
        if isinstance(v, str) and v.startswith("ERROR"):
            res["ok"] = False
    return res
