"""检测画面中央的 "F 点击采集 / F 采集" 提示。

设计：两阶段模板匹配
  阶段 1：定位不透明的浅灰圆角 "F" 键帽（背景无关，分数很稳）
  阶段 2：在键帽右侧固定偏移处校验提示文案，支持多套文案模板（meta.json 的 texts 列表），
          实机存在两种提示：`点击采集`（4 字）与 `采集`（2 字，如"感染西瓜"），任一命中即可：
          - plain  : 灰度归一化互相关 (TM_CCOEFF_NORMED)
          - masked : 只在白色笔画像素上做归一化互相关（更抗背景干扰）
  命中条件：key >= key_th 且 plain >= text_th 且 masked >= masked_th

支持多尺度：按帧尺寸推导候选缩放（UI 像素固定 / UI 等比缩放两种情形都覆盖），
命中后立即短路返回，负帧才遍历全部候选尺度。

两种调用方式：
  detect(frame)                                  # 传整帧（灰度/BGR/BGRA 均可）
  detect_roi(gray_roi, x0, y0, full_w, full_h)   # 只抓了 ROI 小图时用，坐标自动还原到整帧
"""
from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from core.paths import default_templates  # noqa: E402

DEFAULT_TEMPLATES = default_templates()


def to_gray(img: np.ndarray) -> np.ndarray:
    """单通道直接返回；BGR / BGRA 转灰度。"""
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


@dataclass
class Detection:
    hit: bool = False
    label: str = ""              # 命中的提示文案（如 "点击采集" / "采集"）
    key_score: float = 0.0
    text_score: float = 0.0      # plain NCC
    masked_score: float = 0.0    # 白色笔画掩码 NCC
    scale: float = 1.0
    box: Optional[Tuple[int, int, int, int]] = None   # 提示块在整帧中的 (x0, y0, x1, y1)
    roi: Optional[Tuple[int, int, int, int]] = None   # 整帧坐标系下的搜索区域


def _masked_ncc(patch: np.ndarray, templ: np.ndarray, mask: np.ndarray) -> float:
    """在 patch 上滑动 templ（±pad 像素），返回带掩码的归一化互相关最大值。"""
    th, tw = templ.shape
    ph, pw = patch.shape
    if ph < th or pw < tw:
        return -1.0
    m = mask.astype(np.float32)
    msum = float(m.sum())
    if msum < 10:
        return -1.0
    tf = templ.astype(np.float32)
    bm = float((tf * m).sum() / msum)
    tf_c = (tf - bm) * m
    b2 = float((tf_c * tf_c).sum())
    if b2 < 1e-6:
        return -1.0
    best = -1.0
    for dy in range(ph - th + 1):
        for dx in range(pw - tw + 1):
            a = patch[dy:dy + th, dx:dx + tw].astype(np.float32)
            am = float((a * m).sum() / msum)
            ac = (a - am) * m
            den = np.sqrt(float((ac * ac).sum()) * b2)
            if den < 1e-6:
                continue
            v = float((ac * tf_c).sum() / den)
            if v > best:
                best = v
    return best


class PromptDetector:
    def __init__(
        self,
        templates_dir: str = DEFAULT_TEMPLATES,
        roi: Sequence[float] = (0.40, 0.34, 0.90, 0.72),
        key_th: float = 0.68,
        text_th: float = 0.62,
        masked_th: float = 0.38,
        scales: Optional[Sequence[float]] = None,
        pad: int = 4,
    ):
        """roi: 相对整帧的搜索范围 (x0, y0, x1, y1)，0~1 比例；
        scales: 显式指定候选缩放列表（如 [1.0] 最快）；None 时按帧尺寸自动推导。"""
        with open(os.path.join(templates_dir, "meta.json"), "r", encoding="utf-8") as f:
            self.meta = json.load(f)
        self.key_t = cv2.imread(os.path.join(templates_dir, "keycap.png"), cv2.IMREAD_GRAYSCALE)
        if self.key_t is None:
            raise FileNotFoundError(f"键帽模板缺失: {templates_dir}")
        self.ref_w, self.ref_h = self.meta["ref_size"]
        mask_th = int(self.meta.get("mask_threshold", 170))

        # 多套提示文案模板：没写 texts 字段时退回旧的单模板（text.png + offset）
        texts_meta = self.meta.get("texts") or [
            {"name": "点击采集", "file": "text.png", "offset": self.meta.get("offset", [56, 1])}
        ]
        self.texts = []
        for tm in texts_meta:
            img = cv2.imread(os.path.join(templates_dir, tm.get("file", "text.png")), cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise FileNotFoundError(f"文字模板缺失: {tm.get('file')}")
            m = (img >= int(tm.get("mask_threshold", mask_th))).astype(np.uint8)
            off = tm.get("offset", [56, 1])
            self.texts.append({"name": str(tm.get("name", "prompt")), "img": img, "mask": m,
                               "off": (float(off[0]), float(off[1]))})

        self.roi = tuple(float(v) for v in roi)
        self.key_th = float(key_th)
        self.text_th = float(text_th)
        self.masked_th = float(masked_th)
        self.scales = [float(s) for s in scales] if scales else None
        self.pad = int(pad)
        # 尺度锁定：同一帧尺寸下命中过一次后，记住命中的尺度，之后只按该尺度搜索（负帧从 ~9 次匹配降到 1 次，提速约 4 倍）；
        # 连续 LOCK_PROBE_MISSES 帧未命中则解除锁定重新全量搜索（防止窗口缩放/UI 改动后卡死在错误尺度）。
        self._lock = None            # (w, h, scale)
        self._lock_misses = 0
        self.LOCK_PROBE_MISSES = 150

    # ---------- helpers ----------
    def pixel_roi(self, w: int, h: int) -> Tuple[int, int, int, int]:
        """整帧尺寸 (w,h) 下 ROI 的像素坐标 (x0,y0,x1,y1)。"""
        rx0, ry0, rx1, ry1 = self.roi
        x0 = max(0, min(w - 8, int(round(rx0 * w))))
        y0 = max(0, min(h - 8, int(round(ry0 * h))))
        x1 = max(x0 + 8, min(w, int(round(rx1 * w))))
        y1 = max(y0 + 8, min(h, int(round(ry1 * h))))
        return x0, y0, x1, y1

    def candidate_scales(self, w: int, h: int) -> List[float]:
        if self.scales:
            return list(self.scales)
        if self._lock is not None and self._lock[0] == w and self._lock[1] == h:
            return [self._lock[2]]
        # 三种假设：UI 随宽度缩放、UI 随高度缩放、UI 像素固定(1.0)；各放宽 ±4%
        # 顺序按优先级：缩略/窗口化的截图先试 W/ref_w（与实测 1440x810 吻合）
        base = [w / float(self.ref_w), h / float(self.ref_h), 1.0]
        out: List[float] = []
        for b in base:
            for m in (1.0, 0.96, 1.04):
                s = b * m
                if s < 0.3 or s > 2.5:
                    continue
                if all(abs(s - o) / o > 0.02 for o in out):
                    out.append(round(s, 4))
        return out

    # ---------- core ----------
    def _match_at_scale(self, gray_crop, s, ox, oy):
        """gray_crop: ROI 灰度图，左上角在整帧的 (ox, oy)。返回 dict 或 None。"""
        ch, cw = gray_crop.shape[:2]
        interp = cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR
        kw = max(8, int(round(self.key_t.shape[1] * s)))
        kh = max(8, int(round(self.key_t.shape[0] * s)))
        if cw <= kw or ch <= kh:
            return None
        k = self.key_t if s == 1.0 else cv2.resize(self.key_t, (kw, kh), interpolation=interp)
        res = cv2.matchTemplate(gray_crop, k, cv2.TM_CCOEFF_NORMED)
        _, kmax, _, loc = cv2.minMaxLoc(res)
        kmax = float(kmax)
        kx, ky = int(loc[0]), int(loc[1])  # ROI 局部坐标

        best = None
        for tx in self.texts:
            img, tmask = tx["img"], tx["mask"]
            off_x, off_y = tx["off"]
            tw = max(8, int(round(img.shape[1] * s)))
            th = max(8, int(round(img.shape[0] * s)))
            t = img if s == 1.0 else cv2.resize(img, (tw, th), interpolation=interp)
            tm = tmask if s == 1.0 else cv2.resize(tmask, (tw, th), interpolation=cv2.INTER_NEAREST)
            if int(tm.sum()) < 12:  # 极小尺度下掩码太少会不稳，退化为亮像素阈值
                tm = (t >= max(130, int(t.max() * 0.78))).astype(np.uint8)

            ax = kx + int(round(off_x * s))
            ay = ky + int(round(off_y * s))
            p = self.pad
            px0, py0 = max(0, ax - p), max(0, ay - p)
            px1, py1 = min(cw, ax + tw + p), min(ch, ay + th + p)
            patch = gray_crop[py0:py1, px0:px1]
            plain = masked = -1.0
            if patch.shape[0] >= th and patch.shape[1] >= tw:
                plain = float(cv2.matchTemplate(patch, t, cv2.TM_CCOEFF_NORMED).max())
                masked = _masked_ncc(patch, t, tm)

            box = (
                ox + kx, oy + ky,
                int(round(ox + kx + (off_x + img.shape[1]) * s)),
                int(round(oy + ky + max(self.key_t.shape[0], off_y + img.shape[0]) * s)),
            )
            hit = (kmax >= self.key_th) and (plain >= self.text_th) and (masked >= self.masked_th)
            cand = {"hit": hit, "name": tx["name"], "key": kmax, "plain": plain, "masked": masked,
                    "scale": float(s), "box": box, "rank": kmax + max(0.0, plain) + max(0.0, masked)}
            if hit:
                return cand
            if best is None or cand["rank"] > best["rank"]:
                best = cand
        return best

    def detect_roi(self, gray_roi: np.ndarray, x0: int, y0: int, full_w: int, full_h: int) -> Detection:
        """gray_roi: 整帧中 ROI 区域的灰度小图（左上角在整帧的 (x0,y0)）。"""
        roi_box = self.pixel_roi(full_w, full_h)
        best: Optional[Detection] = None
        best_rank = -1e9
        locked = self._lock is not None and self._lock[0] == full_w and self._lock[1] == full_h
        for s in self.candidate_scales(full_w, full_h):
            r = self._match_at_scale(gray_roi, s, x0, y0)
            if r is None:
                continue
            d = Detection(hit=r["hit"], label=r["name"], key_score=r["key"], text_score=r["plain"],
                          masked_score=r["masked"], scale=r["scale"], box=r["box"], roi=roi_box)
            if d.hit:
                self._lock = (full_w, full_h, d.scale)
                self._lock_misses = 0
                return d
            if r["rank"] > best_rank:
                best_rank, best = r["rank"], d
        if locked:
            self._lock_misses += 1
            if self._lock_misses >= self.LOCK_PROBE_MISSES:
                self._lock = None
                self._lock_misses = 0
        if best is None:
            return Detection(hit=False, roi=roi_box)
        return best

    def detect(self, frame: np.ndarray) -> Detection:
        """整帧输入（灰度 / BGR / BGRA）。"""
        gray = to_gray(frame)
        h, w = gray.shape[:2]
        x0, y0, x1, y1 = self.pixel_roi(w, h)
        return self.detect_roi(np.ascontiguousarray(gray[y0:y1, x0:x1]), x0, y0, w, h)


class CollectingDetector:
    """检测角色「采集中」进度条（采集状态指示）。

    基准坐标系：1440x810 游戏客户区；其它分辨率按 k = 整帧宽 / 1440 缩放。
    画面特征（实机录像确认）：
      - 屏幕中央偏下固定位置有一条橙色实心横条（13 行高，左边缘固定，填充长度随进度增长）；
      - 横条上方是白色『采集中』三字。
    判定：横条检测到填充（>= min_fill）且 文字 NCC >= text_th 才算采集中，避免橙色物体/挥砍特效误触发。
    """

    def __init__(self, templates_dir: str = DEFAULT_TEMPLATES):
        with open(os.path.join(templates_dir, "meta.json"), "r", encoding="utf-8") as f:
            meta = json.load(f)
        cfg = meta.get("collecting")
        self.enabled = bool(cfg)
        if not self.enabled:
            return
        self.base_w, self.base_h = cfg.get("base_size", [1440, 810])
        self.text_xy = cfg["text_xy"]
        self.text_th = float(cfg.get("text_th", 0.40))
        self.min_fill = float(cfg.get("min_fill", 4.0))
        self.bar = cfg["bar"]
        self.t = cv2.imread(os.path.join(templates_dir, cfg["text_file"]), cv2.IMREAD_GRAYSCALE)
        if self.t is None:
            self.enabled = False

    @staticmethod
    def _orange(bgr: np.ndarray) -> np.ndarray:
        """橙色填充条掩码（HSV 范围）。"""
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        h = hsv[..., 0].astype(np.int16)
        s = hsv[..., 1].astype(np.int16)
        v = hsv[..., 2].astype(np.int16)
        return (h >= 8) & (h <= 32) & (s >= 110) & (v >= 150)

    def detect(self, frame: np.ndarray, offx: int = 0, offy: int = 0, k: float = 1.0) -> float:
        """frame: 整帧或 ROI 裁剪图（BGR/BGRA）；offx/offy: 该图左上角在整帧的坐标；k = 整帧宽 / 1440。
        返回进度条填充长度（基准像素，0 = 未检测到『采集中』）。"""
        if not self.enabled or frame.ndim != 3 or frame.shape[2] < 3:
            return 0.0
        bgr = frame[:, :, :3]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY if frame.shape[2] == 4 else cv2.COLOR_BGR2GRAY)
        H, W = gray.shape[:2]
        bar = self.bar
        bx0 = int(round((bar["left"] - 10) * k - offx))
        bx1 = int(round((bar["left"] + bar["max_fill"] + 14) * k - offx))
        by0 = int(round((bar["y0"] - 3) * k - offy))
        by1 = int(round((bar["y1"] + 3) * k - offy))
        bx0, by0 = max(0, bx0), max(0, by0)
        bx1, by1 = min(W, bx1), min(H, by1)
        fill = 0.0
        if bx1 - bx0 >= 6 and by1 - by0 >= 4:
            m = self._orange(bgr[by0:by1, bx0:bx1])
            left_local = bar["left"] * k - offx - bx0
            tol = max(2.0, 8.0 * k)
            min_run = max(2.0, 4.0 * k)
            runs = []
            for row in m:
                r = row.astype(np.int8)
                d = np.diff(np.concatenate(([0], r, [0])))
                for s0, e0 in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
                    if abs(s0 - left_local) <= tol and (e0 - s0) >= min_run:
                        runs.append(e0 - s0)
                        break
            need = max(3, int(round(bar["rows"] * k * 0.7)))
            if len(runs) >= need:
                fill = float(np.median(runs)) / max(k, 0.1)
        if fill < self.min_fill:
            return 0.0
        # 文字校验：横条上方固定位置应出现『采集中』
        tw = max(8, int(round(self.t.shape[1] * k)))
        th = max(8, int(round(self.t.shape[0] * k)))
        ax = int(round(self.text_xy[0] * k - offx))
        ay = int(round(self.text_xy[1] * k - offy))
        p = max(3, int(round(5 * k)))
        px0, py0, px1, py1 = ax - p, ay - p, ax + tw + p, ay + th + p
        if px0 < 0 or py0 < 0 or px1 > W or py1 > H:
            return 0.0
        t = self.t if abs(k - 1.0) < 1e-6 else cv2.resize(
            self.t, (tw, th), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
        txt = float(cv2.matchTemplate(gray[py0:py1, px0:px1], t, cv2.TM_CCOEFF_NORMED).max())
        return fill if txt >= self.text_th else 0.0


class HungerMeter:
    """读取左上角黄色『饱食度』条（饥饿线）的数值（0~max_value，默认满值 150）。

    基准坐标系 1440x810；其它分辨率按 k = 整帧宽 / 1440 缩放。
    做法：固定区域内测黄色填充条的长度占比（容器 75px 宽 ↔ 150），不依赖 OCR；
    实测数字 63 时填充 31px → 62.0（误差约 ±1~2）。
    """

    def __init__(self, templates_dir: str = DEFAULT_TEMPLATES):
        with open(os.path.join(templates_dir, "meta.json"), "r", encoding="utf-8") as f:
            meta = json.load(f)
        cfg = meta.get("hunger")
        self.enabled = bool(cfg)
        if not self.enabled:
            return
        self.base_w, self.base_h = cfg.get("base_size", [1440, 810])
        b = cfg["bar"]
        self.x0, self.y0, self.x1, self.y1 = float(b["x0"]), float(b["y0"]), float(b["x1"]), float(b["y1"])
        self.max_value = float(cfg.get("max_value", 150))
        self.pad = float(cfg.get("grab_pad", 5))

    def grab_box(self, k: float = 1.0) -> Tuple[int, int, int, int]:
        """需要抓取的 HUD 区域（整帧坐标，基准按 k 缩放）→ (x0, y0, x1, y1)。"""
        p = self.pad
        return (int(round((self.x0 - p) * k)), int(round((self.y0 - p) * k)),
                int(round((self.x1 + p) * k)), int(round((self.y1 + p) * k)))

    def measure(self, crop: np.ndarray, offx: int = 0, offy: int = 0, k: float = 1.0) -> Optional[float]:
        """crop: 包含 grab_box 的 BGR/BGRA 图（左上角在整帧的 (offx, offy)）。
        返回估算的饱食度数值；看不清返回 None。"""
        if not self.enabled or crop is None or crop.ndim != 3 or crop.shape[2] < 3:
            return None
        bgr = crop[:, :, :3]
        H, W = bgr.shape[:2]
        bx0 = int(round(self.x0 * k - offx))
        bx1 = int(round(self.x1 * k - offx))
        by0 = int(round(self.y0 * k - offy))
        by1 = int(round(self.y1 * k - offy))
        bx0, by0 = max(0, bx0), max(0, by0)
        bx1, by1 = min(W, bx1), min(H, by1)
        if bx1 - bx0 < 5 or by1 - by0 < 3:
            return None
        hsv = cv2.cvtColor(bgr[by0:by1, bx0:bx1], cv2.COLOR_BGR2HSV)
        h = hsv[..., 0].astype(np.int16)
        s = hsv[..., 1].astype(np.int16)
        v = hsv[..., 2].astype(np.int16)
        yellow = (h >= 12) & (h <= 34) & (s >= 90) & (v >= 140)
        col_cnt = yellow.sum(axis=0)
        need = max(1, int(round((by1 - by0) * 0.6)))
        valid = np.where(col_cnt >= need)[0]
        if len(valid) == 0:
            return 0.0
        if valid.min() > max(1, int(round(2 * k))):  # 填充应从最左开始，否则认为没看清
            return None
        fill = int(valid.max()) + 1
        ratio = fill / float(bx1 - bx0)
        return float(max(0.0, min(self.max_value, ratio * self.max_value)))


class ActionDetector:
    """角色采集动作识别（进度条缺失时的兜底）。

    背景：游戏偶发 bug 时角色已经在采集（挥动工具），但屏幕中央的『采集中』进度条不出现，
    此时只能靠角色的动作判断。做法：
      - 输入引擎裁好的角色区域（默认整帧 40%~52% 宽、40%~70% 高，覆盖角色躯干与武器挥动范围）；
      - 缩到 120px 宽灰度 + 高斯模糊，与约 delta 秒前的帧做绝对差，取平均差作为「动作能量」；
      - 排除提示框与进度条区域（避免 UI 出现/消失被误当成动作）；
      - 自适应阈值：维护静息运动基线 baseline（只用静息帧慢速 EMA 更新），
        threshold = clip(gain * baseline + bias, floor, ceil)；也可传 fixed_th 固定阈值；
      - 0.5s 内至少 confirm_frames 帧超过阈值才算「动作中」，并用 hold 秒保持，桥接连续挥动之间的间隙。
    """

    def __init__(
        self,
        fixed_th: float = 0.0,
        th_floor: float = 15.0,
        th_gain: float = 1.5,
        th_bias: float = 5.5,
        th_ceil: float = 45.0,
        delta: float = 0.10,
        hold: float = 0.40,
        confirm_frames: int = 3,
        confirm_window: float = 0.40,
        width: int = 120,
        # 角色躯干/武器挥动集中在画面中央 40%~52% 宽、40%~70% 高（由 476 帧实机采集录像标定：
        # 采集时该区域运动能量中位数 ~25，待机提示可见时 ~10，取阈值 ~16 可兼顾召回与零误报）
        roi: Tuple[float, float, float, float] = (0.40, 0.40, 0.52, 0.70),
        exclude: Sequence[Tuple[float, float, float, float]] = (),
    ):
        self.fixed_th = float(fixed_th) if (fixed_th and fixed_th > 0) else 0.0
        self.th_floor, self.th_gain, self.th_bias, self.th_ceil = float(th_floor), float(th_gain), float(th_bias), float(th_ceil)
        self.delta = float(delta)
        self.hold = float(hold)
        self.confirm_frames = int(confirm_frames)
        self.confirm_window = float(confirm_window)
        self.width = int(width)
        self.roi = tuple(float(v) for v in roi)
        # 把整帧归一化坐标的排除框换算成裁剪图内的归一化坐标
        rx0, ry0, rx1, ry1 = self.roi
        self._exclude_rel = [
            ((e[0] - rx0) / (rx1 - rx0), (e[1] - ry0) / (ry1 - ry0),
             (e[2] - rx0) / (rx1 - rx0), (e[3] - ry0) / (ry1 - ry0))
            for e in exclude
        ]
        self._mask = None
        self._buf = deque(maxlen=90)
        self._flags = deque(maxlen=180)
        self.baseline: Optional[float] = None
        self.threshold = self.fixed_th or self.th_floor
        self.last_score = 0.0
        self.last_flag_t = -1e9
        self.motion_active = False

    def reset(self) -> None:
        """清空帧历史与动作状态（保留静息基线），用于按键后/进度条出现时重新开始观察。"""
        self._buf.clear()
        self._flags.clear()
        self.last_score = 0.0
        self.last_flag_t = -1e9
        self.motion_active = False

    def update(self, frame: np.ndarray, now: float) -> Tuple[float, bool]:
        """喂入一帧角色区域裁剪图（BGR/BGRA/灰度），返回 (动作能量 score, 是否动作中)。"""
        if frame is None or getattr(frame, "size", 0) == 0:
            return 0.0, self.motion_active
        if frame.ndim == 2:
            g = frame
        elif frame.shape[2] == 4:
            g = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        else:
            g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = g.shape[:2]
        if w < 16 or h < 16:
            return 0.0, self.motion_active
        sw = self.width
        sh = max(8, int(round(sw * h / float(w))))
        small = cv2.resize(g, (sw, sh), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (5, 5), 0).astype(np.int16)
        if self._mask is None or self._mask.shape != (sh, sw):
            m = np.ones((sh, sw), np.float32)
            for (x0, y0, x1, y1) in self._exclude_rel:
                ix0 = max(0, min(sw, int(round(x0 * sw))))
                ix1 = max(0, min(sw, int(round(x1 * sw))))
                iy0 = max(0, min(sh, int(round(y0 * sh))))
                iy1 = max(0, min(sh, int(round(y1 * sh))))
                if ix1 > ix0 and iy1 > iy0:
                    m[iy0:iy1, ix0:ix1] = 0.0
            self._mask = m > 0.5

        self._buf.append((now, small))
        score = 0.0
        if len(self._buf) >= 2:
            target = now - self.delta
            past = None
            best = 1e9
            for ts, fr in self._buf:
                if ts >= now - 0.015:
                    continue
                d = abs(ts - target)
                if d < best:
                    best, past = d, fr
            if past is not None and best <= self.delta * 0.6:
                df = np.abs(small - past)
                score = float(df[self._mask].mean())

        # 静息基线（只在远离动作的帧更新，避免动作把基线抬高导致漏判）
        if self.baseline is None and score > 0:
            self.baseline = float(min(score, self.th_floor * 0.8))
        if self.baseline is not None:
            if score < self.threshold * 0.9 and (now - self.last_flag_t) > self.hold:
                self.baseline = 0.98 * self.baseline + 0.02 * min(score, self.threshold * 0.9)
        if self.fixed_th > 0:
            self.threshold = self.fixed_th
        else:
            base = self.baseline if self.baseline is not None else self.th_floor / max(self.th_gain, 0.1)
            self.threshold = float(min(self.th_ceil, max(self.th_floor, self.th_gain * base + self.th_bias)))

        if score >= self.threshold:
            self._flags.append(now)
            self.last_flag_t = now
        max_age = max(self.hold, self.confirm_window)
        while self._flags and now - self._flags[0] > max_age:
            self._flags.popleft()
        recent = sum(1 for t in self._flags if now - t <= self.confirm_window)
        self.motion_active = bool(recent >= self.confirm_frames and (now - self.last_flag_t) <= self.hold)
        self.last_score = score
        return score, self.motion_active
