"""采集引擎：在后台线程里跑「抓屏 -> 两阶段模板匹配 -> 状态机 -> 按 F」。

命令行 (app.py) 与图形界面 (gui.py) 共用本引擎，保证逻辑只有一份。
通过回调向外部汇报：
  on_log(text, level)     带时间戳的日志行；level: info/state/press/warn/error
  on_stats(dict)          每 stats_interval 秒一次的阶段统计
  on_frame(dict)          限频的识别预览（ROI 彩图 + 命中框 + 分数）
  on_state(state)         状态变化: running / paused / waiting_window / stopped / error
"""
from __future__ import annotations

import ctypes
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

import cv2
import numpy as np

from core.capture import ScreenCapture, WgcCapture, WindowCapture
from core.detector import ActionDetector, CollectingDetector, HungerMeter, PromptDetector
from core.input_sim import KeyPresser, post_key
from core.paths import default_templates

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VK_F8, VK_F9 = 0x77, 0x78


def now_str() -> str:
    t = time.time()
    return time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % int((t % 1) * 1000)


def _key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


@dataclass
class EngineConfig:
    templates: str = field(default_factory=default_templates)
    window: str = "明日之后"          # 标题子串；"" 表示整屏
    monitor: int = 1
    region: Optional[tuple] = None
    roi: tuple = (0.40, 0.34, 0.90, 0.72)   # 下沿 0.72 需覆盖『采集中』进度条(y 546..560@1440x810)
    key_th: float = 0.68   # 键帽阈值：略放宽以捕获渐显首帧（真正的判别靠文字分数，负例 text 仅 0.1~0.3）
    text_th: float = 0.62
    masked_th: float = 0.38
    scales: Optional[tuple] = None
    fps: float = 30.0
    confirm: int = 1   # 连续命中多少帧即按键；阈值余量很大，1 帧即可（更快）
    release: int = 2
    # 采集状态识别（识别屏幕上的『采集中』进度条）：
    #   识别到采集中 -> 绝不按 F（避免打断动作）；采集结束 -> 立即解除冷却、响应下一个提示；
    #   按下后在 retry_interval 内没看到采集中 -> 认为没抢到/未生效，立刻解除冷却允许再按。
    use_collect_state: bool = True
    retry_interval: float = 0.9     # 按 F 后停顿观察窗口(秒)：期间绝不重复按 F，等角色进入『采集中』；到时仍没进入才判没抢到
    collect_hold: float = 0.30      # 进度条信号保持(秒)：桥接进度条检测的偶发单帧漏检
    # 角色动作兜底：游戏 bug 导致『采集中』进度条不显示时，按 F 后提示消失 / 角色在挥动采集动作都视为采集中
    action_fallback: bool = True
    action_th: float = 0.0          # 动作能量阈值；0=自适应（基线*1.5+5.5，限制在 15~45）
    action_max: float = 6.0         # 动作兜底最长持续时间(秒)：连续动作超过该时长视为误判，恢复按 F
    action_hold: float = 0.40       # 动作信号保持(秒)：桥接连续挥动之间的间隙
    action_min_prompt_gone: int = 3 # 按 F 后提示连续消失多少帧即视为进入采集（≈0.1s）
    # 饱食度（左上角黄色饥饿条）自动进食：低于阈值时依次按食物快捷键
    eat_enabled: bool = True
    eat_threshold: float = 30.0     # 饱食度低于此值时吃东西（满值 150）
    eat_keys: str = "9,7"           # 依次按下的按键：先按 9 打开食物小窗，再按小窗里的食物键（默认 7）
    eat_key_gap: float = 0.2        # 两次进食按键之间的间隔(秒)
    eat_cooldown: float = 3.0       # 进食后至少隔多久再判断/再吃一次(秒)
    hunger_interval: float = 0.3    # 多久读一次饱食度(秒)
    # 以下两项仅在 use_collect_state=False（关闭状态识别、用纯时间冷却）时生效
    min_interval: float = 3.0       # 两次按键最小间隔(秒)
    repress: float = 0.0            # 补按间隔(秒)：0=关闭
    hold: float = 0.04
    key: str = "f"
    dry_run: bool = False
    ignore_focus: bool = False
    use_wgc: bool = True           # 后台抓屏：Windows Graphics Capture 抓窗口自身内容，游戏被其他窗口遮挡仍可识别
    background_keys: bool = True   # 后台按键：游戏不在前台时用 PostMessage 向游戏窗口投递按键（否则只在游戏前台时按键）
    record_dir: Optional[str] = None
    record_interval: float = 0.25
    stats_interval: float = 10.0
    enable_hotkeys: bool = True


class CollectEngine(threading.Thread):
    def __init__(self, cfg: EngineConfig, on_log=None, on_stats=None, on_frame=None, on_state=None):
        super().__init__(daemon=True, name="CollectEngine")
        self.cfg = cfg
        self._on_log: Callable = on_log or (lambda *a: None)
        self._on_stats: Callable = on_stats or (lambda *a: None)
        self._on_frame: Callable = on_frame or (lambda *a: None)
        self._on_state: Callable = on_state or (lambda *a: None)

        self._stop_evt = threading.Event()
        self._paused = False
        self._state = "idle"
        self._win: Optional[WindowCapture] = None
        self._presser: Optional[KeyPresser] = None
        self._mode = "monitor"
        self._preview_interval = 1.0 / 8.0
        self._snap_lock = threading.Lock()
        self._snap = {"fps": 0.0, "hit": False, "label": "", "key": 0.0, "text": 0.0, "masked": 0.0,
                      "scale": 0.0, "presses": 0, "paused": False, "state": "idle", "frames": 0,
                      "hit_frames": 0, "hit_rate": 0.0, "collecting": False, "collect_ratio": 0.0,
                      "collect_src": "", "action_score": 0.0, "action_thresh": 0.0, "hunger": None}
        self._collector = None
        self._hunger = None
        self._ui_scale = None      # 由提示检测命中的 scale 得到真实 UI 缩放（相对 2560x1600 基准）
        self._mon_cap = None       # 整屏模式下的 ScreenCapture（用于裁 HUD 小区域）
        self._hunger_cap = None    # 整屏模式下饱食度条子区域捕获
        self._hunger_cap_k = None
        self._action = None         # ActionDetector：角色动作兜底
        self._act_cap = None        # 整屏模式下角色区域子捕获
        self._act_cap_box = None
        self._f_presses = 0        # F 键按下次数（不含进食按键）

    # ---------------- 对外控制 ----------------
    @property
    def state(self) -> str:
        return self._state

    @property
    def paused(self) -> bool:
        return self._paused

    def snapshot(self) -> dict:
        with self._snap_lock:
            s = dict(self._snap)
        s["paused"] = self._paused
        s["state"] = self._state
        return s

    def pause(self):
        if self.is_alive() and not self._paused:
            self._paused = True
            self._log("PAUSED 已暂停", "state")
            self._set_state("paused")

    def resume(self):
        if self.is_alive() and self._paused:
            self._paused = False
            self._log("RESUMED 已继续", "state")
            self._set_state("running")

    def toggle_pause(self):
        self.pause() if not self._paused else self.resume()

    def stop(self):
        self._stop_evt.set()

    def activate_game(self) -> bool:
        """把游戏窗口拉到前台（开始/继续采集时调用）。"""
        if self._win is not None:
            return self._win.activate()
        return True

    # ---------------- 内部工具 ----------------
    def _log(self, text: str, level: str = "info"):
        try:
            self._on_log(f"[{now_str()}] {text}", level)
        except Exception:
            pass

    def _set_state(self, state: str):
        if state == self._state:
            return
        self._state = state
        try:
            self._on_state(state)
        except Exception:
            pass

    def _make_window_capture(self):
        """按配置创建窗口捕获：优先 WGC（后台/遮挡可用），不可用时回退 MSS 屏幕抓取。"""
        cfg = self.cfg
        if getattr(cfg, "use_wgc", True):
            try:
                return WgcCapture(cfg.window)
            except Exception as e:
                self._log(f"WGC 后台抓屏不可用（{e}），回退屏幕抓取（需窗口可见）", "warn")
        return WindowCapture(cfg.window)

    def _send_key(self, key: str) -> bool:
        """发送一次按键：游戏在前台 -> 真实键盘事件(SendInput)；在后台 -> PostMessage 投递到游戏窗口。
        返回是否发送成功（dry-run 时不调用）。"""
        if self._presser is None:
            return False
        if self._win is not None and not self._win.is_foreground():
            return post_key(self._win.hwnd, key)
        self._presser.hold = self.cfg.hold
        self._presser.press(key)
        return True

    def _grab_and_detect(self):
        """只抓 ROI 小区域（窗口/整屏一致）-> 灰度 -> detect_roi。返回 (ROI 的 BGRA 图, Detection)。"""
        if self._mode == "window":
            raw = self._win.grab_roi(self._rx0, self._ry0, self._rx1, self._ry1)
        else:
            raw = self._roi_cap.grab()
        if raw is None:
            return None, None
        gray = cv2.cvtColor(raw, cv2.COLOR_BGRA2GRAY)
        return raw, self._det.detect_roi(gray, self._rx0, self._ry0, self._W, self._H)

    def _grab_action_crop(self):
        """抓角色/武器动作区域（由 ActionDetector.roi 决定，默认整帧 40%~52% 宽、40%~70% 高）。"""
        if self._action is None:
            return None
        rx0, ry0, rx1, ry1 = self._action.roi
        ax0 = max(0, min(self._W - 16, int(rx0 * self._W)))
        ay0 = max(0, min(self._H - 16, int(ry0 * self._H)))
        ax1 = max(ax0 + 16, min(self._W, int(rx1 * self._W)))
        ay1 = max(ay0 + 16, min(self._H, int(ry1 * self._H)))
        if self._mode == "window":
            return self._win.grab_roi(ax0, ay0, ax1, ay1)
        if self._mon_cap is None:
            return None
        if self._act_cap is None or self._act_cap_box != (ax0, ay0, ax1, ay1):
            self._act_cap = self._mon_cap.sub(ax0, ay0, ax1, ay1)
            self._act_cap_box = (ax0, ay0, ax1, ay1)
        return self._act_cap.grab()

    def _sample_hunger(self):
        """抓左上角饱食度条小图并估算数值。UI 缩放未知时按候选缩放从小到大试探，取第一个有效结果。"""
        try:
            if self._hunger is None or not self._hunger.enabled:
                return None
            if self._ui_scale:
                base_k = self._ui_scale / 0.5625
                ks = sorted({round(base_k * f, 4) for f in (0.94, 0.97, 1.0, 1.03, 1.06)})
            else:
                ks = sorted(set(round(s / 0.5625, 4) for s in self._det.candidate_scales(self._W, self._H)))
            for k in ks:
                x0, y0, x1, y1 = self._hunger.grab_box(k)
                if self._mode == "window":
                    crop = self._win.grab_roi(x0, y0, x1, y1)
                else:
                    if self._mon_cap is None:
                        return None
                    if self._hunger_cap_k != k:
                        self._hunger_cap = self._mon_cap.sub(x0, y0, x1, y1)
                        self._hunger_cap_k = k
                    crop = self._hunger_cap.grab() if self._hunger_cap is not None else None
                if crop is None:
                    return None
                v = self._hunger.measure(crop, x0, y0, k)
                if v is not None:
                    return v
            return None
        except Exception:
            return None

    # ---------------- 线程主体 ----------------
    def run(self):
        cfg = self.cfg
        try:
            self._det = PromptDetector(
                templates_dir=cfg.templates, roi=cfg.roi,
                key_th=cfg.key_th, text_th=cfg.text_th, masked_th=cfg.masked_th, scales=cfg.scales,
            )
        except Exception as e:  # 模板缺失等
            self._log(f"初始化失败: {e}", "error")
            self._set_state("error")
            return
        try:
            self._collector = CollectingDetector(cfg.templates)
        except Exception as e:  # 采集状态探测器不可用时退回纯时间冷却
            self._collector = None
            self._log(f"采集状态探测器初始化失败(已退回时间冷却): {e}", "warn")
        try:
            self._hunger = HungerMeter(cfg.templates)
        except Exception as e:
            self._hunger = None
            self._log(f"饱食度检测初始化失败(已关闭自动进食): {e}", "warn")
        self._action = None
        if cfg.use_collect_state and cfg.action_fallback:
            try:
                self._action = ActionDetector(fixed_th=cfg.action_th, hold=cfg.action_hold)
            except Exception as e:
                self._action = None
                self._log(f"动作兜底识别初始化失败(仅用进度条): {e}", "warn")
        self._act_cap = None
        self._act_cap_box = None

        # 抓屏方式：窗口模式找不到游戏窗口时直接报错退出，不静默退回整屏（避免误抓别的窗口后乱按键）
        self._win = None
        if cfg.window:
            try:
                self._win = self._make_window_capture()
            except RuntimeError as e:
                self._log(f"{e}。请先打开游戏窗口再开始；确需整屏抓取请用命令行 --window \"\"", "error")
                self._set_state("error")
                return
        if self._win is not None:
            self._mode = "window"
            self._W, self._H = self._win.size
            self._rx0, self._ry0, self._rx1, self._ry1 = self._det.pixel_roi(self._W, self._H)
            self._roi_cap = None
            kind = "WGC后台抓屏" if isinstance(self._win, WgcCapture) else "MSS屏幕抓取(需窗口可见)"
            mode_txt = f"WINDOW '{self._win.title}' hwnd={self._win.hwnd} client={self._W}x{self._H} [{kind}] (只抓 ROI)"
        else:
            self._mode = "monitor"
            cap = ScreenCapture(monitor=cfg.monitor, region=cfg.region)
            self._W, self._H = cap.size
            self._rx0, self._ry0, self._rx1, self._ry1 = self._det.pixel_roi(self._W, self._H)
            self._roi_cap = cap.sub(self._rx0, self._ry0, self._rx1, self._ry1)
            self._mon_cap = cap
            mode_txt = f"MONITOR screen={self._W}x{self._H}"

        self._log(f"{mode_txt} roi={(self._rx0, self._ry0, self._rx1, self._ry1)} "
                  f"scales={self._det.candidate_scales(self._W, self._H)}")
        state_on = bool(cfg.use_collect_state and self._collector is not None and self._collector.enabled)
        self._log(f"key_th={cfg.key_th} text_th={cfg.text_th} masked_th={cfg.masked_th} confirm={cfg.confirm} "
                  f"采集状态识别={'开' if state_on else '关(时间冷却 min_interval=%.2fs)' % cfg.min_interval} "
                  f"按后停顿={cfg.retry_interval}s 动作兜底={'开' if self._action is not None else '关'} "
                  f"自动进食={'开(<%.0f按%s)' % (cfg.eat_threshold, cfg.eat_keys) if (cfg.eat_enabled and self._hunger is not None and self._hunger.enabled) else '关'} "
                  f"| {'DRY-RUN(不按键)' if cfg.dry_run else 'LIVE(会按 F)'}")
        self._log("F8=暂停/继续  F9=停止")

        if not cfg.dry_run:
            self._presser = KeyPresser(key=cfg.key, hold=cfg.hold)
            if self._win is not None:
                ok = self._win.activate()
                self._log("已把游戏窗口切到前台" if ok else "未能自动切到游戏窗口，请手动点一下游戏画面", "info" if ok else "warn")

        rec_dir = cfg.record_dir
        if rec_dir:
            os.makedirs(rec_dir, exist_ok=True)

        paused = self._paused
        armed = True
        hit_run = miss_run = 0
        last_press = -1e9
        last_rec = 0.0
        last_prev = 0.0
        presses_win = hits_win = frames_win = 0
        t_start = t_stat = time.perf_counter()
        next_frame = t_start
        prev_f8 = prev_f9 = False
        frame_times = deque(maxlen=30)
        last_skip_log = -1e9
        last_refind = 0.0
        total_frames = total_hits = 0
        cooldown_until = -1e9      # 早于该时刻不按 F
        prev_collecting = False     # 上一帧的采集状态（平滑后）
        collect_t0 = 0.0           # 本次『采集中』开始时刻
        last_collect_t = -1e9      # 最近一次检测到『采集中』的时刻
        last_hunger = -1e9         # 上次读饱食度的时刻
        hunger = None              # 最近一次读到的饱食度
        eat_ready_at = -1e9        # 早于该时刻不进食（进食冷却）
        prompt_gone_count = 0       # 按 F 后提示连续消失的帧数
        prompt_gone_collect = False # 按 F 后提示消失 -> 推定已进入采集
        prev_act = False            # 上一帧动作信号
        action_run_start = 0.0      # 本轮连续动作开始时刻（限时用）
        action_cap_warned = False
        act_score = 0.0
        collect_src = ""            # bar / action / prompt
        self._set_state("running" if paused is False else "paused")

        try:
            while not self._stop_evt.is_set():
                try:
                    raw, d = self._grab_and_detect()
                except Exception as e:  # 抓屏偶发异常（如 BitBlt 被拒）不应让引擎线程崩溃
                    if self._state != "waiting_window":
                        self._log(f"抓屏异常: {e}，等待恢复…", "warn")
                        self._set_state("waiting_window")
                    time.sleep(0.2)
                    continue
                if raw is None:
                    if self._state != "waiting_window":
                        self._log("游戏窗口不可见/最小化，等待窗口恢复…", "warn")
                        self._set_state("waiting_window")
                    now_m = time.perf_counter()
                    if self._win is not None and not self._win.alive() and now_m - last_refind > 1.0:
                        last_refind = now_m
                        try:
                            self._win = self._make_window_capture()
                        except Exception:
                            pass
                    time.sleep(0.15)
                    continue
                now = time.perf_counter()
                frame_times.append(now)
                frames_win += 1
                total_frames += 1
                if d.hit:
                    total_hits += 1
                    if d.scale and d.key_score >= 0.80:   # 只用高分命中校准 UI 缩放，避免擦边帧带偏
                        self._ui_scale = float(d.scale)

                # ---- 采集状态识别 ①：检测『采集中』进度条 ----
                fill = 0.0
                state_on = bool(cfg.use_collect_state and self._collector is not None and self._collector.enabled)
                if state_on:
                    k_hud = (self._ui_scale / 0.5625) if self._ui_scale else (self._W / 1440.0)
                    fill = self._collector.detect(raw, self._rx0, self._ry0, k_hud)
                    if fill > 0:
                        last_collect_t = now
                bar_collecting = bool(state_on and (now - last_collect_t) <= cfg.collect_hold)

                # ---- 采集状态识别 ②：角色动作兜底（游戏 bug 时进度条不出现）----
                act_score = 0.0
                act_active = False
                if state_on and self._action is not None and not paused:
                    if bar_collecting:
                        # 进度条已确认采集中：无需动作判断；清空历史避免进度条消失后拿旧帧算出假动作
                        self._action.reset()
                    else:
                        act_raw = self._grab_action_crop()
                        if act_raw is not None:
                            act_score, act_active = self._action.update(act_raw, now)
                act_eff = False
                if act_active:
                    if not prev_act:
                        action_run_start = now
                    if (now - action_run_start) <= cfg.action_max:
                        act_eff = True
                    elif not action_cap_warned:
                        action_cap_warned = True
                        self._log(f"角色动作信号持续超过 {cfg.action_max:.1f}s 且无进度条 -> 视为误判，恢复按 F 判断", "warn")
                else:
                    action_cap_warned = False
                prev_act = act_active

                # ---- 采集状态识别 ③：按 F 后提示消失 -> 推定已进入采集（不显示进度条也成立）----
                if state_on and (not armed) and (not d.hit) and (now - last_press) <= cfg.action_max and not bar_collecting:
                    prompt_gone_count += 1
                else:
                    prompt_gone_count = 0
                if prompt_gone_count >= cfg.action_min_prompt_gone:
                    prompt_gone_collect = True
                if d.hit or bar_collecting or (now - last_press) > cfg.action_max:
                    prompt_gone_collect = False

                inferred_collect = bool(state_on and prompt_gone_collect and not bar_collecting)
                action_collect = bool(state_on and act_eff and (not bar_collecting)
                                      and (d.hit or (not armed) or prompt_gone_collect))
                collecting = bool(bar_collecting or inferred_collect or action_collect)
                if bar_collecting:
                    collect_src = "bar"
                elif inferred_collect:
                    collect_src = "prompt"
                elif action_collect:
                    collect_src = "action"
                else:
                    collect_src = ""

                # ---- 热键（全局生效，游戏在前台时也能用）----
                if cfg.enable_hotkeys:
                    f8, f9 = _key_down(VK_F8), _key_down(VK_F9)
                    if f8 and not prev_f8:
                        if self._paused:
                            self._paused = False
                            self._log("RESUMED 已继续", "state")
                            self._set_state("running")
                        else:
                            self._paused = True
                            self._log("PAUSED 已暂停", "state")
                            self._set_state("paused")
                    prev_f8, prev_f9 = f8, f9
                    if f9 and not prev_f9:
                        self._log("F9 停止", "state")
                        self._stop_evt.set()
                        break
                paused = self._paused
                if paused and self._state == "running":
                    self._set_state("paused")
                elif not paused and self._state == "paused":
                    self._set_state("running")
                if self._state == "waiting_window":  # 窗口恢复
                    self._set_state("paused" if paused else "running")

                # ---- 状态机 ----
                if d.hit:
                    hit_run += 1
                    miss_run = 0
                    hits_win += 1
                else:
                    miss_run += 1
                    hit_run = 0

                if not paused:
                    action = None
                    if state_on:
                        # ===== 状态驱动：靠『采集中』进度条判断角色是否真的在采集 =====
                        if collecting:
                            # 采集中：保持未武装，即使提示出现也不按（避免打断动作）
                            if not prev_collecting:
                                collect_t0 = now
                                if collect_src == "bar":
                                    self._log("检测到『采集中』[进度条]：角色进入采集状态", "state")
                                elif collect_src == "prompt":
                                    self._log("检测到『采集中』[提示消失]：按 F 后提示消失，推定已进入采集（无进度条兜底）", "state")
                                else:
                                    th = self._action.threshold if self._action is not None else 0.0
                                    self._log(f"检测到『采集中』[角色动作]：进度条缺失，按角色动作判定进入采集"
                                              f"（动作能量 {act_score:.1f} / 阈值 {th:.1f}）", "state")
                            armed = False
                        else:
                            if prev_collecting:
                                self._log(f"『采集中』结束（约 {now - collect_t0:.1f}s）-> 解除冷却并重新武装", "state")
                                # 保护：若这次“采集中”很快结束（<按后停顿，可能是提示闪烁），仍要等观察窗结束再按
                                cooldown_until = max(now, last_press + cfg.retry_interval)
                                armed = True
                            elif (not armed) and now >= cooldown_until:
                                # 按后观察窗口内没出现任何采集迹象：大概率没抢到/未生效 -> 解除冷却，允许立刻再按
                                armed = True
                                extra = ""
                                if self._action is not None:
                                    th = self._action.threshold
                                    base = self._action.baseline if self._action.baseline is not None else 0.0
                                    extra = f"（动作能量 {act_score:.1f} / 阈值 {th:.1f}，静息基线 {base:.1f}，未检测到角色动作）"
                                self._log(f"按后 {cfg.retry_interval:.1f}s 内未进入采集中（可能没抢到）{extra}-> 解除冷却，重新武装", "state")
                            if armed and hit_run >= cfg.confirm and now >= cooldown_until:
                                action = "press"
                    else:
                        # ===== 传统时间冷却模式（关闭采集状态识别时使用） =====
                        if not armed:
                            if miss_run >= cfg.release:
                                armed = True
                                self._log("prompt gone -> re-armed", "state")
                            elif cfg.repress > 0 and hit_run >= 1 and (now - last_press) >= cfg.repress:
                                action = "repress"
                        elif hit_run >= cfg.confirm and (now - last_press) >= cfg.min_interval:
                            action = "press"

                    if action:
                        in_bg = (not cfg.dry_run) and (self._win is not None) and (not self._win.is_foreground())
                        if (not cfg.dry_run) and (not cfg.ignore_focus) and in_bg and (not cfg.background_keys):
                            if now - last_skip_log > 2.0:
                                last_skip_log = now
                                self._log(f"HIT key={d.key_score:.3f} text={d.text_score:.3f} 但游戏窗口不在前台(且未开后台按键) -> 跳过按键", "warn")
                        else:
                            if action == "press":
                                armed = False
                            last_press = now
                            self._f_presses += 1
                            prompt_gone_count = 0
                            prompt_gone_collect = False
                            if self._action is not None:
                                self._action.reset()   # 从按键时刻重新观察动作，避免按键前的动作/移动残留
                                prev_act = False
                                action_cap_warned = False
                            if state_on:
                                cooldown_until = now + cfg.retry_interval   # 等观察窗口看是否出现『采集中』
                            if not cfg.dry_run:
                                if self._send_key(cfg.key):
                                    presses_win += 1
                                elif now - last_skip_log > 2.0:
                                    last_skip_log = now
                                    self._log("后台按键投递失败（PostMessage 被拒）-> 本次按键未生效", "warn")
                            self._log(f"{'PRESS F' if action == 'press' else 'REPRESS F'}  [{d.label}] key={d.key_score:.3f} "
                                      f"text={d.text_score:.3f} masked={d.masked_score:.3f} scale={d.scale:.3f} box={d.box}"
                                      + ("  [后台投递]" if (in_bg and cfg.background_keys) else ""), "press")
                prev_collecting = collecting

                # ---- 饱食度（左上角黄色饥饿条）与自动进食 ----
                if self._hunger is not None and self._hunger.enabled and (now - last_hunger) >= cfg.hunger_interval:
                    last_hunger = now
                    hv = self._sample_hunger()
                    if hv is not None:
                        hunger = hv
                if (not paused) and cfg.eat_enabled and hunger is not None and now >= eat_ready_at:
                    # 采集中 / 刚按完 F 的观察窗内不进食，避免打断动作
                    if hunger < cfg.eat_threshold and (not collecting) and (now - last_press) >= 0.35:  # 刚按完 F 的 0.35s 内不进食，给动作起手留空间
                        keys = [kk.strip() for kk in str(cfg.eat_keys).replace("，", ",").split(",") if kk.strip()]
                        in_bg = self._win is not None and not self._win.is_foreground()
                        focus_block = (not cfg.dry_run) and (not cfg.ignore_focus) and in_bg and (not cfg.background_keys)
                        if keys and not focus_block:
                            eat_ready_at = now + cfg.eat_cooldown
                            self._log(f"饱食度 {hunger:.0f} < {cfg.eat_threshold:.0f} -> 吃东西：按 {'、'.join(keys)}"
                                      + ("（dry-run 不按键）" if cfg.dry_run else "")
                                      + ("  [后台投递]" if (in_bg and cfg.background_keys and not cfg.dry_run) else ""), "press")
                            if not cfg.dry_run:
                                for idx, kk in enumerate(keys):
                                    if idx:
                                        time.sleep(max(0.0, cfg.eat_key_gap - cfg.hold))
                                    self._send_key(kk)

                # ---- 录制 ROI 小图（积累 CNN 数据 / 复盘）----
                if rec_dir and (now - last_rec) >= cfg.record_interval:
                    last_rec = now
                    crop = raw[:, :, :3]  # raw 已经是 ROI 小图
                    tag = "pos" if d.hit else "neg"
                    try:
                        name = (f"{time.strftime('%Y%m%d_%H%M%S')}_{int((time.time() % 1) * 1000):03d}_{tag}"
                                f"_k{d.key_score:.2f}_p{d.text_score:.2f}_m{d.masked_score:.2f}.jpg")
                        cv2.imwrite(os.path.join(rec_dir, name), crop, [cv2.IMWRITE_JPEG_QUALITY, 88])
                    except Exception as e:
                        self._log(f"保存录制失败: {e}", "warn")

                # ---- 预览回调（限频）----
                if now - last_prev >= self._preview_interval:
                    last_prev = now
                    img = raw[:, :, :3]  # raw 已经是 ROI 小图
                    box = None
                    if d.box is not None:
                        box = (d.box[0] - self._rx0, d.box[1] - self._ry0, d.box[2] - self._rx0, d.box[3] - self._ry0)
                    try:
                        self._on_frame({"image": np.ascontiguousarray(img), "box": box, "hit": d.hit, "label": d.label,
                                        "key": d.key_score, "text": d.text_score, "masked": d.masked_score,
                                        "scale": d.scale, "roi_size": (self._rx1 - self._rx0, self._ry1 - self._ry0)})
                    except Exception:
                        pass

                # ---- 快照（GUI 轮询）----
                fps_now = 0.0
                if len(frame_times) >= 2:
                    span = frame_times[-1] - frame_times[0]
                    if span > 1e-3:
                        fps_now = (len(frame_times) - 1) / span
                with self._snap_lock:
                    max_fill = float(self._collector.bar["max_fill"]) if self._collector is not None else 1.0
                    self._snap.update({"fps": fps_now, "hit": d.hit, "label": d.label, "key": d.key_score, "text": d.text_score,
                                       "masked": d.masked_score, "scale": d.scale,
                                       "presses": self._f_presses,
                                       "frames": total_frames, "hit_frames": total_hits,
                                       "hit_rate": (total_hits / total_frames) if total_frames else 0.0,
                                       "collecting": collecting,
                                       "collect_ratio": min(1.0, fill / max_fill) if max_fill > 0 else 0.0,
                                       "collect_src": (collect_src if collecting else ""),
                                       "action_score": round(float(act_score), 1),
                                       "action_thresh": round(float(self._action.threshold), 1) if self._action is not None else 0.0,
                                       "hunger": (round(float(hunger), 1) if hunger is not None else None)})

                # ---- 阶段统计 ----
                if cfg.stats_interval > 0 and now - t_stat >= cfg.stats_interval:
                    el = now - t_stat
                    self._on_stats({"elapsed": el, "fps": frames_win / el, "frames": frames_win,
                                    "hits": hits_win, "presses": presses_win,
                                    "key": d.key_score, "text": d.text_score, "masked": d.masked_score,
                                    "scale": d.scale, "state": self._state})
                    t_stat, frames_win, hits_win, presses_win = now, 0, 0, 0

                # ---- 限速 ----
                period = 1.0 / max(1.0, cfg.fps)
                next_frame += period
                slack = next_frame - time.perf_counter()
                if slack > 0:
                    time.sleep(slack)
                elif slack < -0.5:
                    next_frame = time.perf_counter()
        finally:
            try:
                if self._win is not None and hasattr(self._win, "stop"):
                    self._win.stop()
            except Exception:
                pass
            el = time.perf_counter() - t_start
            self._log(f"已停止，运行 {el:.1f}s，按 F {self._f_presses} 次" + (f"，总按键 {self._presser.count} 次" if self._presser else ""), "info")
            self._set_state("stopped")
