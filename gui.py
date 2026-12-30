"""明日之后「F 点击采集」自动采集 —— 图形界面 (PyQt6)。

直接运行: python gui.py   （推荐双击 run_gui.bat，会自动请求管理员权限）
界面功能: 开始 / 暂停(F8) / 停止(F9)、实时识别预览与分数、参数调整、运行日志、权限状态。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from core.paths import app_dir, default_icon, is_frozen, resource_dir  # noqa: E402

APP_DIR = app_dir()       # 可写目录：ui_config.json / logs / 录制文件（打包后 = exe 所在目录）
RES_DIR = resource_dir()  # 只读资源目录：templates / assets（打包后 = PyInstaller 解包目录）

try:
    from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal  # noqa: E402
    from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap  # noqa: E402
    from PyQt6.QtWidgets import (  # noqa: E402
        QAbstractSpinBox, QApplication, QCheckBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
        QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
        QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
    )
except Exception as _e:  # 缺 PyQt6 等：pythonw 没有控制台，弹框 + 写日志
    _msg = f"启动界面失败（缺少依赖或程序损坏）:\n{_e}\n\n可尝试安装: pip install PyQt6"
    try:
        os.makedirs(os.path.join(APP_DIR, "logs"), exist_ok=True)
        with open(os.path.join(APP_DIR, "logs", "gui_crash.log"), "a", encoding="utf-8") as _f:
            _f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + _msg + "\n" + traceback.format_exc() + "\n")
        ctypes.windll.user32.MessageBoxW(None, _msg, "自动采集控制台", 0x10)
    except Exception:
        pass
    sys.exit(1)

from core.capture import find_window, set_dpi_aware  # noqa: E402
from core.engine import CollectEngine, EngineConfig  # noqa: E402
from core.version import APP_NAME, APP_TITLE as APP_TITLE_FULL, APP_VERSION, REPO_URL  # noqa: E402

CONFIG_PATH = os.path.join(APP_DIR, "ui_config.json")
# 窗口标题故意不含 "明日之后"，避免引擎按标题查找游戏窗口时匹配到 GUI 自己
APP_TITLE = f"{APP_TITLE_FULL} v{APP_VERSION}"
WINDOW_TITLE_SUB = "明日之后"

CONFIG_VERSION = 8

DEFAULTS = {
    "config_version": CONFIG_VERSION,
    "fps": 30.0,
    "confirm": 1,
    # 采集状态识别（『采集中』进度条）：采集中不按 F，采集结束/没抢到立刻解除冷却
    "use_collect_state": True,
    # 角色动作兜底：进度条不显示时，按 F 后提示消失 / 角色挥动动作都视为采集中
    "action_fallback": True,
    # 按 F 后停顿观察窗口(秒)：期间绝不重复按，等角色进入『采集中』
    "retry_interval": 0.9,
    # 后台挂机：WGC 抓窗口内容（被其他窗口遮挡仍可识别）；游戏不在前台时用 PostMessage 投递按键
    "use_wgc": True,
    "background_keys": True,
    # 饱食度（左上角黄色饥饿条）自动进食
    "eat_enabled": True,
    "eat_threshold": 30,
    "eat_keys": "9,7",
    # 以下两项仅在关闭采集状态识别（纯时间冷却）时生效
    # 0=关闭补按：提示出现时只按一次，等提示消失后再武装
    "repress": 0.0,
    "min_interval": 3.0,
    "hold": 0.04,
    "dry_run": False,
    "record": False,
    "record_dir": "logs/rec",
}

QSS = """
* { font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; font-size: 13px; color: #e6e9ef; }
QWidget#root { background: #0f1217; }
QFrame#card { background: #171c24; border: 1px solid #242c39; border-radius: 12px; }
QLabel#title { font-size: 21px; font-weight: 700; color: #f3f6fa; }
QLabel#sub { color: #7d8798; font-size: 12px; }
QLabel#section { color: #8b95a7; font-size: 12px; font-weight: 600; }
QLabel#hint { color: #6b7688; font-size: 12px; }
QLabel#badgeOk { background: rgba(53,208,127,0.13); color: #35d07f; border: 1px solid rgba(53,208,127,0.35);
                 border-radius: 11px; padding: 4px 11px; font-size: 12px; font-weight: 600; }
QLabel#badgeWarn { background: rgba(242,184,75,0.12); color: #f2b84b; border: 1px solid rgba(242,184,75,0.38);
                   border-radius: 11px; padding: 4px 11px; font-size: 12px; font-weight: 600; }
QLabel#winState { color: #8b95a7; font-size: 12px; }
QPushButton#primary { background: #2fbf71; color: #07130c; font-weight: 700; font-size: 14px;
                      border: none; border-radius: 9px; padding: 11px 24px; }
QPushButton#primary:hover { background: #3cd282; }
QPushButton#primary:pressed { background: #28aa64; }
QPushButton#primary:disabled { background: #1f2b25; color: #52705f; }
QPushButton#secondary { background: #232c39; color: #dfe6f0; border: 1px solid #33404f; border-radius: 9px;
                        padding: 11px 20px; font-size: 14px; }
QPushButton#secondary:hover { background: #2b3646; }
QPushButton#secondary:disabled { background: #1a2029; color: #4f5b6c; border-color: #222a35; }
QPushButton#danger { background: #3a2226; color: #ff8585; border: 1px solid #5c2f36; border-radius: 9px;
                     padding: 11px 20px; font-size: 14px; }
QPushButton#danger:hover { background: #472930; }
QPushButton#danger:disabled { background: #1e1a1c; color: #5c4a4d; border-color: #2a2224; }
QPushButton#ghost { background: transparent; color: #8fb7ff; border: 1px solid #2c3a52; border-radius: 8px;
                    padding: 5px 11px; font-size: 12px; }
QPushButton#ghost:hover { background: #16202e; }
QPushButton#link { background: transparent; color: #8fb7ff; border: none; padding: 2px 4px; font-size: 12px; }
QPushButton#link:hover { color: #b9d2ff; }
QLabel#pill { border-radius: 12px; padding: 5px 15px; font-weight: 700; font-size: 12px; background: #232a35; color: #9aa4b5; }
QLabel#pill[state="running"] { background: rgba(53,208,127,0.16); color: #35d07f; }
QLabel#pill[state="paused"] { background: rgba(242,184,75,0.16); color: #f2b84b; }
QLabel#pill[state="waiting_window"] { background: rgba(242,184,75,0.12); color: #d9a441; }
QLabel#pill[state="stopped"] { background: #232a35; color: #8b95a7; }
QLabel#pill[state="error"] { background: rgba(239,91,91,0.16); color: #ef6b6b; }
QLabel#statNum { font-size: 20px; font-weight: 700; color: #f3f6fa; }
QLabel#statKey { color: #7d8798; font-size: 11px; }
QLabel#scoreName { color: #7d8798; font-size: 12px; }
QLabel#scoreVal { font-size: 14px; font-weight: 700; color: #9aa4b5; font-family: Consolas, "Microsoft YaHei UI"; }
QLabel#scoreVal[hot="true"] { color: #35d07f; }
QLabel#hitChip { border-radius: 10px; padding: 3px 11px; font-size: 12px; font-weight: 700;
                 background: #222a35; color: #8b95a7; }
QLabel#hitChip[hit="true"] { background: rgba(53,208,127,0.18); color: #35d07f; }
QLabel#hitChip[hit="collect"] { background: rgba(242,184,75,0.18); color: #f2b84b; }
QLabel#preview { background: #0b0e13; border: 1px solid #1f2733; border-radius: 9px; color: #5c6778; font-size: 13px; }
QPlainTextEdit#log { background: #0b0e13; border: 1px solid #1f2733; border-radius: 9px; color: #b9c3d3;
                     font-family: Consolas, "Microsoft YaHei UI"; font-size: 12px; padding: 6px; }
QSpinBox, QDoubleSpinBox, QLineEdit { background: #0e131a; border: 1px solid #2a3442; border-radius: 7px;
                                      padding: 5px 8px; color: #e6e9ef; selection-background-color: #2fbf71; }
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus { border-color: #2fbf71; }
QCheckBox { spacing: 8px; color: #c6cedb; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #3a4759; background: #0e131a; }
QCheckBox::indicator:checked { background: #2fbf71; border-color: #2fbf71; }
"""


class Bridge(QObject):
    log_sig = pyqtSignal(str, str)
    frame_sig = pyqtSignal(object)
    state_sig = pyqtSignal(str)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def probe_window(title_sub: str):
    """返回 (是否找到, 客户区宽, 高)。"""
    hwnd, _ = find_window(title_sub)
    if not hwnd:
        return False, 0, 0
    from ctypes import wintypes
    u = ctypes.windll.user32
    wr = wintypes.RECT()
    u.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(wr))
    return True, wr.right - wr.left, wr.bottom - wr.top


def make_icon() -> QIcon:
    ico = default_icon()
    if os.path.exists(ico):
        return QIcon(ico)
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#2fbf71"))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setPen(QColor("#07130c"))
    f = QFont("Segoe UI", 30)
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "F")
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        set_dpi_aware()
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(make_icon())
        self.resize(1080, 978)
        self.setMinimumSize(1000, 946)

        self.cfg_data = self._load_cfg()
        self.engine: CollectEngine | None = None
        self.bridge = Bridge()
        self.bridge.log_sig.connect(self.on_log)
        self.bridge.frame_sig.connect(self.on_frame)
        self.bridge.state_sig.connect(self.on_state)
        self.admin = is_admin()
        self._last_pix: QPixmap | None = None

        self._build_ui()
        self._apply_style()
        self._refresh_perm_badge()
        self._update_buttons("stopped")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(150)
        self.win_timer = QTimer(self)
        self.win_timer.timeout.connect(self._refresh_window_state)
        self.win_timer.start(2000)
        self._refresh_window_state()

        self.append_log(f"[{time.strftime('%H:%M:%S')}] 就绪。点击「开始采集」启动；F8 暂停/继续，F9 停止（全局热键）。", "info")

    # ---------------- 配置 ----------------
    def _load_cfg(self) -> dict:
        data = dict(DEFAULTS)
        saved = {}
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
        except Exception:
            pass
        data.update(saved)
        ver = int(saved.get("config_version", 1))
        if ver < CONFIG_VERSION:
            if ver < 4:   # 旧版默认值：关闭补按、拉大间隔；v4 起提速到 30fps / 确认 1 帧
                data["repress"] = DEFAULTS["repress"]
                data["fps"] = DEFAULTS["fps"]
                data["confirm"] = DEFAULTS["confirm"]
            if ver < 5:   # v5：新增采集状态识别（默认开），最小间隔默认 3.0s（仅关闭状态识别时生效）
                data["use_collect_state"] = True
                data["min_interval"] = DEFAULTS["min_interval"]
            if ver < 6:   # v6：按后停顿 0.9s + 饱食度自动进食
                data["retry_interval"] = DEFAULTS["retry_interval"]
                data["eat_enabled"] = DEFAULTS["eat_enabled"]
                data["eat_threshold"] = DEFAULTS["eat_threshold"]
                data["eat_keys"] = DEFAULTS["eat_keys"]
            if ver < 7:   # v7：后台抓屏(WGC) + 后台按键(PostMessage)
                data["use_wgc"] = DEFAULTS["use_wgc"]
                data["background_keys"] = DEFAULTS["background_keys"]
            if ver < 8:   # v8：角色动作兜底（进度条缺失时按动作判断采集中）
                data["action_fallback"] = DEFAULTS["action_fallback"]
            data["config_version"] = CONFIG_VERSION
        return data

    def _save_cfg(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.cfg_data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---------------- UI 构建 ----------------
    def _card(self) -> QFrame:
        fr = QFrame()
        fr.setObjectName("card")
        return fr

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(20, 16, 20, 14)
        main.setSpacing(12)

        # ---- 顶栏 ----
        head = QHBoxLayout()
        head.setSpacing(10)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        title = QLabel("PeachGet · 自动采集")
        title.setObjectName("title")
        sub = QLabel("识别「F 点击采集 / F 采集」→ 自动按 F  ·  采集状态识别  ·  饱食度自动进食")
        sub.setObjectName("sub")
        tbox.addWidget(title)
        tbox.addWidget(sub)
        head.addLayout(tbox)
        head.addStretch(1)
        self.win_state = QLabel("游戏窗口: 检测中…")
        self.win_state.setObjectName("winState")
        head.addWidget(self.win_state)
        self.btn_elevate = QPushButton("以管理员身份重启")
        self.btn_elevate.setObjectName("ghost")
        self.btn_elevate.clicked.connect(self.relaunch_admin)
        head.addWidget(self.btn_elevate)
        self.badge_perm = QLabel("")
        head.addWidget(self.badge_perm)
        main.addLayout(head)

        # ---- 控制卡 ----
        ctrl = self._card()
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        self.btn_start = QPushButton("▶  开始采集")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self.on_start)
        self.btn_pause = QPushButton("⏸  暂停  F8")
        self.btn_pause.setObjectName("secondary")
        self.btn_pause.clicked.connect(self.on_pause)
        self.btn_stop = QPushButton("⏹  停止  F9")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.clicked.connect(self.on_stop)
        cl.addWidget(self.btn_start)
        cl.addWidget(self.btn_pause)
        cl.addWidget(self.btn_stop)
        cl.addSpacing(6)
        self.pill = QLabel("已停止")
        self.pill.setObjectName("pill")
        self.pill.setProperty("state", "stopped")
        cl.addWidget(self.pill)
        cl.addStretch(1)

        for name in ("FPS", "已按键", "命中率", "饱食度"):
            box = QVBoxLayout()
            box.setSpacing(0)
            num = QLabel("--")
            num.setObjectName("statNum")
            num.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            key = QLabel(name)
            key.setObjectName("statKey")
            key.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            box.addWidget(num)
            box.addWidget(key)
            cl.addLayout(box)
            cl.addSpacing(14)
            setattr(self, {"FPS": "st_fps", "已按键": "st_press", "命中率": "st_hit", "饱食度": "st_hunger"}[name], num)
        main.addWidget(ctrl)

        # ---- 中部：预览 + 设置 ----
        body = QHBoxLayout()
        body.setSpacing(12)

        # 预览卡
        prev_card = self._card()
        pv = QVBoxLayout(prev_card)
        pv.setContentsMargins(16, 12, 16, 14)
        pv.setSpacing(8)
        phead = QHBoxLayout()
        pl = QLabel("识别预览")
        pl.setObjectName("section")
        phead.addWidget(pl)
        phead.addStretch(1)
        self.hit_chip = QLabel("未命中")
        self.hit_chip.setObjectName("hitChip")
        self.hit_chip.setProperty("hit", "false")
        self.hit_chip.setFixedHeight(24)
        self.hit_chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        phead.addWidget(self.hit_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        pv.addLayout(phead)
        self.preview = QLabel("等待开始采集…")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(560, 280)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        pv.addWidget(self.preview)
        srow = QHBoxLayout()
        srow.setSpacing(18)
        self.score_vals = {}
        for key, name in (("key", "键帽 key"), ("text", "文字 text"), ("masked", "掩码 masked"), ("scale", "尺度 scale")):
            srow.addWidget(self._score_widget(key, name))
        srow.addStretch(1)
        pv.addLayout(srow)
        body.addWidget(prev_card, 1)

        # 设置卡
        set_card = self._card()
        set_card.setFixedWidth(318)
        sv = QVBoxLayout(set_card)
        sv.setContentsMargins(16, 12, 16, 14)
        sv.setSpacing(6)
        s1 = QLabel("检测参数"); s1.setObjectName("section"); sv.addWidget(s1)
        grid = QGridLayout(); grid.setHorizontalSpacing(8); grid.setVerticalSpacing(7)
        sv.addLayout(grid)
        r = 0
        self.sp_fps = QDoubleSpinBox(); self.sp_fps.setRange(5, 60); self.sp_fps.setSingleStep(1); self.sp_fps.setDecimals(0)
        self.sp_confirm = QSpinBox(); self.sp_confirm.setRange(1, 10)
        self.sp_repress = QDoubleSpinBox(); self.sp_repress.setRange(0, 10); self.sp_repress.setSingleStep(0.1); self.sp_repress.setDecimals(1); self.sp_repress.setSpecialValueText("关闭")
        self.sp_interval = QDoubleSpinBox(); self.sp_interval.setRange(0.05, 5); self.sp_interval.setSingleStep(0.05); self.sp_interval.setDecimals(2)
        self.sp_hold = QDoubleSpinBox(); self.sp_hold.setRange(0.01, 0.5); self.sp_hold.setSingleStep(0.01); self.sp_hold.setDecimals(2)
        self.sp_retry = QDoubleSpinBox(); self.sp_retry.setRange(0.3, 3.0); self.sp_retry.setSingleStep(0.1); self.sp_retry.setDecimals(2)
        for label, w, tip, key in (
            ("目标帧率 (fps)", self.sp_fps, "每秒检测次数；越高响应越快、CPU 占用越高", "fps"),
            ("确认帧数 (帧)", self.sp_confirm, "连续命中多少帧才按 F（过滤单帧误判）", "confirm"),
            ("按后停顿 (s)", self.sp_retry, "按下 F 后先停这么久，等角色进入『采集中』；停顿期间绝不会再按 F（避免动作还没开始就被第二次 F 打断）。"
                                          "到时仍没进入采集中才判定没抢到并解除冷却。默认 0.9s", "retry_interval"),
            ("补按间隔 (0=关)", self.sp_repress, "默认 0=关闭：提示出现时只按一次，等提示消失后才再次触发。"
                                          "采集动作进行中提示不会消失，填太小(如 1.2s)会打断动作导致卡在原地", "repress"),
            ("最小间隔 (s)", self.sp_interval, "纯时间冷却间隔（仅当关闭“识别采集中状态”时生效），默认 3.0s；开启状态识别后由『采集中』进度条精确控制，不依赖它", "min_interval"),
            ("按住时长 (s)", self.sp_hold, "F 键按下保持时长", "hold"),
        ):
            lb = QLabel(label); lb.setObjectName("scoreName"); lb.setToolTip(tip); w.setToolTip(tip)
            w.setFixedSize(104, 30)  # 固定高度，避免布局压缩时数字被裁掉
            w.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)  # 去掉默认上下箭头，直接输入或滚轮调节
            grid.addWidget(lb, r, 0)
            w.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(w, r, 1, alignment=Qt.AlignmentFlag.AlignRight)
            w.setValue(self.cfg_data[key])
            w.valueChanged.connect(lambda v, k=key: self._on_cfg_changed(k, v))
            r += 1

        line = QFrame(); line.setFrameShape(QFrame.Shape.HLine); line.setStyleSheet("color:#222a35; background:#222a35; max-height:1px;"); sv.addWidget(line)
        s2 = QLabel("运行选项"); s2.setObjectName("section"); sv.addWidget(s2)

        self.cb_dry = QCheckBox("仅检测不按键（dry-run）")
        self.cb_dry.setChecked(bool(self.cfg_data["dry_run"]))
        self.cb_dry.toggled.connect(lambda v: self._on_cfg_changed("dry_run", v))
        sv.addWidget(self.cb_dry)

        self.cb_state = QCheckBox("识别『采集中』状态（抢不到不被冷却卡住）")
        self.cb_state.setToolTip("开启后：屏幕出现『采集中』进度条时绝不按 F（不打断动作）；\n"
                                 "采集结束立即解除冷却响应下一个提示；按下后 0.5s 内没看到『采集中』视为没抢到，立刻允许再按")
        self.cb_state.setChecked(bool(self.cfg_data["use_collect_state"]))
        self.cb_state.toggled.connect(lambda v: self._on_cfg_changed("use_collect_state", v))
        sv.addWidget(self.cb_state)

        self.cb_action = QCheckBox("角色动作兜底（进度条缺失时看动作）")
        self.cb_action.setToolTip("游戏 bug 导致「采集中」进度条不显示时：按 F 后提示消失、或角色/武器区域检测到挥动动作，\n"
                                  "都视为正在采集中，不会重复按 F 打断。动作阈值自适应静息基线；不放心可取消勾选。")
        self.cb_action.setChecked(bool(self.cfg_data["action_fallback"]))
        self.cb_action.toggled.connect(lambda v: self._on_cfg_changed("action_fallback", v))
        sv.addWidget(self.cb_action)

        self.cb_eat = QCheckBox("自动进食（饱食度过低时按食物键）")
        self.cb_eat.setToolTip("识别左上角黄色『饱食度』条（0~150）：低于阈值且角色不在采集中时，依次按下面填写的按键。\n"
                               "默认 9,7 = 先按 9 打开右下角食物小窗，再按小窗里的 7 吃掉对应食物（7 不是快捷栏第 7 格）")
        self.cb_eat.setChecked(bool(self.cfg_data["eat_enabled"]))
        self.cb_eat.toggled.connect(lambda v: self._on_cfg_changed("eat_enabled", v))
        sv.addWidget(self.cb_eat)

        erow = QHBoxLayout(); erow.setSpacing(6)
        lb_th = QLabel("阈值"); lb_th.setObjectName("scoreName")
        self.sp_eat_th = QSpinBox(); self.sp_eat_th.setRange(5, 120); self.sp_eat_th.setFixedSize(62, 30)
        self.sp_eat_th.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.sp_eat_th.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.sp_eat_th.setValue(int(self.cfg_data["eat_threshold"]))
        self.sp_eat_th.valueChanged.connect(lambda v: self._on_cfg_changed("eat_threshold", float(v)))
        lb_keys = QLabel("按键"); lb_keys.setObjectName("scoreName")
        self.ed_eat_keys = QLineEdit(str(self.cfg_data["eat_keys"]))
        self.ed_eat_keys.setFixedSize(64, 30)
        self.ed_eat_keys.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ed_eat_keys.setToolTip("按顺序依次按下，逗号分隔，默认 9,7：先按 9 打开食物小窗，再按小窗里食物对应的键（不是快捷栏第 7 格）")
        self.ed_eat_keys.editingFinished.connect(
            lambda: self._on_cfg_changed("eat_keys", self.ed_eat_keys.text().strip() or "9,7"))
        erow.addWidget(lb_th); erow.addWidget(self.sp_eat_th); erow.addSpacing(4)
        erow.addWidget(lb_keys); erow.addWidget(self.ed_eat_keys); erow.addStretch(1)
        sv.addLayout(erow)
        self.sp_eat_th.setEnabled(self.cb_eat.isChecked()); self.ed_eat_keys.setEnabled(self.cb_eat.isChecked())
        self.cb_eat.toggled.connect(self.sp_eat_th.setEnabled); self.cb_eat.toggled.connect(self.ed_eat_keys.setEnabled)

        self.cb_wgc = QCheckBox("后台抓屏（游戏窗口可被其他窗口遮挡）")
        self.cb_wgc.setToolTip("开启：用 Windows Graphics Capture 抓窗口自身画面；游戏窗口被其他窗口盖住、切到后台也能识别。\n"
                               "注意：窗口最小化时 Windows 不再渲染它，最小化仍无法挂机；关闭则退回屏幕抓取（必须露在屏幕上）")
        self.cb_wgc.setChecked(bool(self.cfg_data["use_wgc"]))
        self.cb_wgc.toggled.connect(lambda v: self._on_cfg_changed("use_wgc", v))
        sv.addWidget(self.cb_wgc)

        self.cb_bkeys = QCheckBox("后台按键（不在前台时用窗口消息投递）")
        self.cb_bkeys.setToolTip("开启：游戏不在前台时，用 PostMessage 把 F / 食物键直接投递到游戏窗口，不需要抢焦点；\n"
                                 "游戏在前台时仍用真实键盘事件。若发现游戏不响应后台按键，取消勾选可恢复“仅前台按键”")
        self.cb_bkeys.setChecked(bool(self.cfg_data["background_keys"]))
        self.cb_bkeys.toggled.connect(lambda v: self._on_cfg_changed("background_keys", v))
        sv.addWidget(self.cb_bkeys)

        self.cb_rec = QCheckBox("录制 ROI 数据（积累 CNN 样本）")
        self.cb_rec.setChecked(bool(self.cfg_data["record"]))
        self.cb_rec.toggled.connect(lambda v: self._on_cfg_changed("record", v))
        sv.addWidget(self.cb_rec)

        drow = QHBoxLayout(); drow.setSpacing(6)
        self.ed_rec = QLineEdit(str(self.cfg_data["record_dir"]))
        self.ed_rec.setEnabled(self.cb_rec.isChecked())
        self.ed_rec.editingFinished.connect(lambda: self._on_cfg_changed("record_dir", self.ed_rec.text().strip() or "logs/rec"))
        self.cb_rec.toggled.connect(self.ed_rec.setEnabled)
        btn_browse = QPushButton("…"); btn_browse.setObjectName("ghost"); btn_browse.setFixedWidth(30)
        btn_browse.clicked.connect(self._browse_rec)
        drow.addWidget(self.ed_rec, 1); drow.addWidget(btn_browse)
        sv.addLayout(drow)

        sv.addStretch(1)
        tip = QLabel("提示：开始后自动把游戏切到前台；游戏在后台被遮挡时仍可识别并投递按键（见运行选项）。")
        tip.setObjectName("hint"); tip.setWordWrap(True)
        sv.addWidget(tip)
        body.addWidget(set_card)
        main.addLayout(body, 1)

        # ---- 日志卡 ----
        log_card = self._card()
        lv = QVBoxLayout(log_card)
        lv.setContentsMargins(16, 10, 16, 12)
        lv.setSpacing(6)
        lhead = QHBoxLayout()
        ll = QLabel("运行日志"); ll.setObjectName("section")
        lhead.addWidget(ll); lhead.addStretch(1)
        btn_clear = QPushButton("清空"); btn_clear.setObjectName("link"); btn_clear.clicked.connect(lambda: self.log_box.clear())
        lhead.addWidget(btn_clear)
        lv.addLayout(lhead)
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(800)
        self.log_box.setFixedHeight(78)
        lv.addWidget(self.log_box)
        main.addWidget(log_card)

        foot = QLabel(f'F8 暂停 / 继续　·　F9 停止　·　'
                      f'<a href="{REPO_URL}" style="color:#5aa9ff; text-decoration:none;">GitHub · v{APP_VERSION}</a>')
        foot.setObjectName("hint")
        foot.setOpenExternalLinks(True)
        foot.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        main.addWidget(foot)

    def _score_widget(self, key: str, name: str) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0); v.setSpacing(1)
        lb = QLabel(name); lb.setObjectName("scoreName")
        val = QLabel("--"); val.setObjectName("scoreVal")
        v.addWidget(lb); v.addWidget(val)
        self.score_vals[key] = val
        return w

    def _apply_style(self):
        self.setStyleSheet(QSS)

    def _browse_rec(self):
        d = QFileDialog.getExistingDirectory(self, "选择录制保存目录", os.path.join(APP_DIR, self.ed_rec.text() or "logs/rec"))
        if d:
            self.ed_rec.setText(d)
            self._on_cfg_changed("record_dir", d)

    # ---------------- 配置变更 ----------------
    def _on_cfg_changed(self, key: str, val):
        self.cfg_data[key] = val
        self._save_cfg()
        if self.engine is not None and self.engine.is_alive():
            cfg = self.engine.cfg
            if key in ("dry_run", "use_wgc", "action_fallback"):
                nm = {"dry_run": "仅检测", "use_wgc": "后台抓屏", "action_fallback": "角色动作兜底"}[key]
                self.append_log(f"[{time.strftime('%H:%M:%S')}] 「{nm}」修改将在下次启动时生效", "warn")
            elif key == "record":
                cfg.record_dir = os.path.join(APP_DIR, self.cfg_data["record_dir"]) if val else None
            elif key == "record_dir":
                if self.cfg_data["record"]:
                    cfg.record_dir = os.path.join(APP_DIR, val)
            else:
                setattr(cfg, key, val)

    # ---------------- 权限 / 窗口状态 ----------------
    def _refresh_perm_badge(self):
        if self.admin:
            self.badge_perm.setObjectName("badgeOk")
            self.badge_perm.setText("管理员 ✓ 可按键")
            self.btn_elevate.setVisible(False)
        else:
            self.badge_perm.setObjectName("badgeWarn")
            self.badge_perm.setText("普通权限 · 按键会被系统拦截")
            self.btn_elevate.setVisible(True)
        self.badge_perm.style().unpolish(self.badge_perm)
        self.badge_perm.style().polish(self.badge_perm)

    def _refresh_window_state(self):
        ok, w, h = probe_window(WINDOW_TITLE_SUB)
        if ok:
            self.win_state.setText(f"游戏窗口: 已找到  {w}×{h}")
            self.win_state.setStyleSheet("color:#35d07f;")
        else:
            self.win_state.setText("游戏窗口: 未找到「明日之后」")
            self.win_state.setStyleSheet("color:#f2b84b;")

    def relaunch_admin(self):
        try:
            if is_frozen():
                # 打包后的 exe：直接以管理员身份重新运行自身
                exe = sys.executable
                params = " ".join(f'"{a}"' for a in sys.argv[1:])
            else:
                exe = sys.executable
                if exe.lower().endswith("python.exe"):
                    exe = exe[: -len("python.exe")] + "pythonw.exe"
                params = " ".join(f'"{a}"' for a in [os.path.abspath(__file__)] + sys.argv[1:])
            ctypes.windll.shell32.ShellExecuteW.restype = ctypes.c_void_p
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, APP_DIR, 1)
            if rc and rc > 32:
                self.append_log(f"[{time.strftime('%H:%M:%S')}] 已请求管理员权限重新启动…", "info")
                QTimer.singleShot(400, self.close)
            else:
                self.append_log(f"[{time.strftime('%H:%M:%S')}] 提权启动被取消或失败 (code={rc})", "warn")
        except Exception as e:
            self.append_log(f"提权失败: {e}", "error")

    # ---------------- 按钮动作 ----------------
    def on_start(self):
        if self.engine is not None and self.engine.is_alive():
            return
        if (not self.admin) and (not self.cb_dry.isChecked()):
            box = QMessageBox(self)
            box.setWindowTitle("需要管理员权限")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("游戏以管理员权限运行，普通权限下 Windows 会拦截模拟按键（能识别但按 F 无效）。")
            box.setInformativeText("建议点「以管理员身份重启」；也可以先用「仅检测模式」看看识别效果。")
            b1 = box.addButton("以管理员身份重启", QMessageBox.ButtonRole.AcceptRole)
            b2 = box.addButton("仅检测运行", QMessageBox.ButtonRole.ActionRole)
            b3 = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked == b1:
                self.relaunch_admin()
                return
            elif clicked == b2:
                self.cb_dry.setChecked(True)
            else:
                return
        self._start_engine()

    def _start_engine(self):
        rec_dir = None
        if self.cb_rec.isChecked():
            d = self.cfg_data.get("record_dir") or "logs/rec"
            rec_dir = d if os.path.isabs(d) else os.path.join(APP_DIR, d)
        cfg = EngineConfig(
            window=WINDOW_TITLE_SUB,
            fps=float(self.sp_fps.value()),
            confirm=int(self.sp_confirm.value()),
            repress=float(self.sp_repress.value()),
            min_interval=float(self.sp_interval.value()),
            hold=float(self.sp_hold.value()),
            dry_run=bool(self.cb_dry.isChecked()),
            record_dir=rec_dir,
            use_collect_state=bool(self.cb_state.isChecked()),
            action_fallback=bool(self.cb_action.isChecked()),
            use_wgc=bool(self.cb_wgc.isChecked()),
            background_keys=bool(self.cb_bkeys.isChecked()),
            retry_interval=float(self.sp_retry.value()),
            eat_enabled=bool(self.cb_eat.isChecked()),
            eat_threshold=float(self.sp_eat_th.value()),
            eat_keys=str(self.ed_eat_keys.text().strip() or "9,7"),
        )
        self._last_pix = None
        self.preview.setText("正在启动…")
        self.engine = CollectEngine(
            cfg,
            on_log=lambda text, level: self.bridge.log_sig.emit(text, level),
            on_frame=lambda info: self.bridge.frame_sig.emit(info),
            on_state=lambda st: self.bridge.state_sig.emit(st),
        )
        self.engine.start()
        self._update_buttons("starting")
        # 兜底：启动完成后把游戏窗口拉回前台（引擎内部也会尝试一次）
        QTimer.singleShot(900, lambda: self.engine.activate_game() if (self.engine and self.engine.is_alive()) else None)

    def on_pause(self):
        if self.engine is None or not self.engine.is_alive():
            return
        was_paused = self.engine.paused
        self.engine.toggle_pause()
        if was_paused:  # 刚点了继续，把游戏切回前台
            QTimer.singleShot(120, lambda: self.engine.activate_game() if (self.engine and self.engine.is_alive()) else None)

    def on_stop(self):
        if self.engine is not None and self.engine.is_alive():
            self.engine.stop()

    # ---------------- 状态 / 回调 ----------------
    def on_state(self, state: str):
        self._update_buttons(state)

    def _update_buttons(self, state: str):
        alive = state in ("running", "paused", "waiting_window", "starting")
        running = state == "running"
        self.btn_start.setEnabled(not alive)
        self.btn_pause.setEnabled(alive)
        self.btn_stop.setEnabled(alive)
        self.btn_pause.setText("⏸  暂停  F8" if running or state == "starting" else "▶  继续  F8")
        pill_map = {
            "starting": ("启动中", "stopped"),
            "running": ("运行中", "running"),
            "paused": ("已暂停", "paused"),
            "waiting_window": ("等待游戏窗口", "waiting_window"),
            "stopped": ("已停止", "stopped"),
            "error": ("出错", "error"),
        }
        text, st = pill_map.get(state, ("已停止", "stopped"))
        self.pill.setText(text)
        self.pill.setProperty("state", st)
        self.pill.style().unpolish(self.pill)
        self.pill.style().polish(self.pill)
        if state in ("stopped", "error"):
            for k in self.score_vals.values():
                k.setText("--")
            if state == "stopped" and getattr(self, "_was_running", False):
                self.preview.setPixmap(QPixmap())
                self.preview.setText("等待开始采集…")
                for k in ("key", "text", "masked", "scale"):
                    self.score_vals[k].setProperty("hot", "false")
                    self.score_vals[k].style().unpolish(self.score_vals[k])
                    self.score_vals[k].style().polish(self.score_vals[k])
                self.hit_chip.setText("未命中")
                self.hit_chip.setProperty("hit", "false")
                self.hit_chip.style().unpolish(self.hit_chip)
                self.hit_chip.style().polish(self.hit_chip)
                self.st_fps.setText("--")
                self.st_hit.setText("--")
                self.st_hunger.setText("--")
                if getattr(self, "_hunger_low", False):
                    self._hunger_low = False
                    self.st_hunger.setStyleSheet("")
        if alive:
            self._was_running = True

    def on_log(self, text: str, level: str):
        self.append_log(text, level)

    def append_log(self, text: str, level: str = "info"):
        color = {"press": "#35d07f", "state": "#8fb7ff", "warn": "#f2b84b", "error": "#ef6b6b"}.get(level, "#b9c3d3")
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.log_box.appendHtml(f'<span style="color:{color}; white-space:pre;">{safe}</span>')
        sb = self.log_box.verticalScrollBar()
        sb.setValue(sb.maximum())

    def on_frame(self, info: dict):
        try:
            img = info["image"]  # BGR contiguous
            h, w = img.shape[:2]
            qimg = QImage(img.data, w, h, 3 * w, QImage.Format.Format_BGR888).copy()
            pix = QPixmap.fromImage(qimg)
            if info.get("box"):
                x0, y0, x1, y1 = info["box"]
                x0, y0 = max(0, x0), max(0, y0)
                x1, y1 = min(w, x1), min(h, y1)
                p = QPainter(pix)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                if info.get("hit"):
                    p.setPen(QPen(QColor(53, 208, 127, 230), 3))
                    p.setBrush(QColor(53, 208, 127, 38))
                else:
                    p.setPen(QPen(QColor(140, 155, 175, 130), 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4, 6, 6)
                if info.get("hit"):
                    f = QFont("Microsoft YaHei UI", 9)
                    f.setBold(True)
                    p.setFont(f)
                    txt = f"命中 {info.get('label', '')} {info.get('text', 0):.2f}".strip()
                    p.drawText(max(4, x0), max(16, y0 - 7), txt)
                p.end()
            self._last_pix = pix
            self._render_preview()
        except Exception as e:  # 预览失败不影响采集
            pass

    def _render_preview(self):
        if self._last_pix is None:
            return
        rect = self.preview.contentsRect().adjusted(6, 6, -6, -6)
        scaled = self._last_pix.scaled(rect.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
        self.preview.setPixmap(scaled)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._render_preview()

    def _tick(self):
        eng = self.engine
        if eng is None:
            return
        s = eng.snapshot()
        alive = eng.is_alive()
        if alive:
            self.st_fps.setText(f"{s['fps']:.0f}" if s["fps"] > 0 else "--")
            self.st_press.setText(str(s["presses"]))
            self.st_hit.setText(f"{s.get('hit_rate', 0.0) * 100:.0f}%" if s.get("frames", 0) > 0 else "--")
            hv = s.get("hunger")
            if hv is None:
                self.st_hunger.setText("--")
                low = False
            else:
                self.st_hunger.setText(f"{hv:.0f}")
                low = bool(s.get("state") == "running" and hv < float(self.sp_eat_th.value()))
            if low != getattr(self, "_hunger_low", None):
                self._hunger_low = low
                self.st_hunger.setStyleSheet("color:#ef6b6b;" if low else "")
        # 分数与命中
        if alive and s.get("state") in ("running", "paused", "waiting_window"):
            self.score_vals["key"].setText(f"{s['key']:.3f}")
            self.score_vals["text"].setText(f"{s['text']:.3f}")
            self.score_vals["masked"].setText(f"{s['masked']:.3f}")
            self.score_vals["scale"].setText(f"{s['scale']:.3f}")
            hit = bool(s["hit"])
            for k in ("key", "text", "masked"):
                self.score_vals[k].setProperty("hot", "true" if (hit and s["state"] != "waiting_window") else "false")
                self.score_vals[k].style().unpolish(self.score_vals[k])
                self.score_vals[k].style().polish(self.score_vals[k])
            collecting = bool(s.get("collecting")) and s["state"] == "running"
            if s["state"] == "paused":
                chip_text, chip_prop = "已暂停", "false"
            elif collecting:
                src = s.get("collect_src", "bar")
                if src == "action":
                    chip_text, chip_prop = "采集中 · 动作", "collect"
                elif src == "prompt":
                    chip_text, chip_prop = "采集中", "collect"
                else:
                    chip_text, chip_prop = f"采集中 {s.get('collect_ratio', 0.0) * 100:.0f}%", "collect"
            elif hit and s["state"] == "running":
                chip_text, chip_prop = f"命中 F {s.get('label') or '点击采集'}", "true"
            else:
                chip_text, chip_prop = "未命中", "false"
            self.hit_chip.setText(chip_text)
            self.hit_chip.setProperty("hit", chip_prop)
            self.hit_chip.style().unpolish(self.hit_chip)
            self.hit_chip.style().polish(self.hit_chip)

    # ---------------- 关闭 ----------------
    def closeEvent(self, ev):
        if self.engine is not None and self.engine.is_alive():
            self.engine.stop()
            self.engine.join(timeout=1.5)
        super().closeEvent(ev)


def _cli_self_check(argv) -> int:
    """--self-check [out.json] [--data-dir DIR]：不打开界面，自检后写 JSON 并退出。"""
    out = os.path.join(APP_DIR, "selfcheck.json")
    data_dir = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--self-check":
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out = argv[i + 1]
                i += 1
        elif a == "--data-dir" and i + 1 < len(argv):
            data_dir = argv[i + 1]
            i += 1
        i += 1
    from core.selfcheck import run_self_check

    res = run_self_check(os.path.join(RES_DIR, "templates"), data_dir or os.path.join(APP_DIR, "data"))
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return 0 if res.get("ok") else 2


def main():
    argv = sys.argv[1:]
    if "--version" in argv:
        try:
            sys.stdout.write(f"{APP_NAME} v{APP_VERSION}\n")
        except Exception:
            pass
        sys.exit(0)
    if "--self-check" in argv:
        sys.exit(_cli_self_check(argv))
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        app = QApplication(sys.argv)
        app.setStyleSheet(QSS)
        app.setWindowIcon(make_icon())
        win = MainWindow()
        win.show()
        sys.exit(app.exec())
    except SystemExit:
        raise
    except Exception:
        # pythonw 无控制台：把崩溃写进 logs/gui_crash.log，方便排查
        try:
            os.makedirs(os.path.join(APP_DIR, "logs"), exist_ok=True)
            with open(os.path.join(APP_DIR, "logs", "gui_crash.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + "GUI crashed\n" + traceback.format_exc() + "\n")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
