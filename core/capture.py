"""屏幕/窗口捕获（Windows）。

三种方式：
  ScreenCapture  固定区域（整屏或 --region 指定区域），GDI BitBlt（mss）
  WindowCapture  跟随游戏窗口客户区（GDI/mss）：要求窗口在屏幕上可见、未被遮挡
  WgcCapture     Windows Graphics Capture (DWM 窗口捕获)：抓窗口自身内容，
                 窗口被其他窗口完全遮挡（后台）时仍然有效；最小化后无新帧（返回 None）
注意：
- 先设置进程 DPI 感知，避免 150% 缩放下坐标被系统虚拟化；
- 独占全屏下 GDI 抓屏可能黑屏，游戏请用「窗口化 / 无边框窗口」。
"""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import numpy as np


def set_dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _new_mss():
    import mss

    cls = getattr(mss, "MSS", None) or mss.mss  # mss>=10.2 推荐 mss.MSS
    return cls()


_USER32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None


def _win_text(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _USER32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
    return buf.value


def _process_name(pid: int) -> str:
    """按 PID 取进程可执行文件名（小写）；取不到返回空字符串。"""
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                      ctypes.POINTER(wintypes.DWORD)]
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            k32.CloseHandle(h)
    except Exception:
        pass
    return ""


# 浏览器/编辑器/终端等窗口标题里可能也带「明日之后」（比如打开本仓库的 GitHub 页面），
# 绝不能把它们当成游戏窗口抓取。
_NON_GAME_PROCS = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "iexplore.exe",
    "explorer.exe", "code.exe", "code - insiders.exe", "notepad.exe", "notepad++.exe", "sublime_text.exe",
    "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "python.exe", "pythonw.exe", "peacheget.exe",
}


def find_window(title_sub: str, exclude: str = "", prefer_process: str = "lifeafter.exe"):
    """按标题子串查找可见顶层窗口，返回 (hwnd, title) 或 (None, "")。

    标题里含「明日之后」的窗口可能不止游戏（例如浏览器打开了本仓库页面），因此：
      1) 优先返回进程名为 prefer_process（游戏 lifeafter.exe）的窗口；
      2) 否则返回第一个非浏览器/终端/本程序进程的匹配窗口；
      3) 浏览器、资源管理器、本程序自身等窗口一律不作为候选。
    """
    pref = (prefer_process or "").lower()
    preferred = []
    fallback = []
    own_pid = os.getpid()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _):
        if not _USER32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            return True
        t = _win_text(hwnd)
        if not t or title_sub not in t or (exclude and exclude in t):
            return True
        pid = wintypes.DWORD(0)
        _USER32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        proc = _process_name(pid.value)
        if pref and proc == pref:
            preferred.append((int(hwnd), t))
            return False  # 找到游戏窗口即可提前结束
        if proc and proc not in _NON_GAME_PROCS:
            fallback.append((int(hwnd), t))
        return True

    _USER32.EnumWindows(_cb, 0)
    if preferred:
        return preferred[0]
    if fallback:
        return fallback[0]
    return (None, "")


def foreground_hwnd() -> int:
    _USER32.GetForegroundWindow.restype = ctypes.c_void_p
    h = _USER32.GetForegroundWindow()
    return int(h) if h else 0


def root_hwnd(hwnd: int) -> int:
    _USER32.GetAncestor.restype = ctypes.c_void_p
    h = _USER32.GetAncestor(ctypes.c_void_p(hwnd), 2)  # GA_ROOT
    return int(h) if h else hwnd


class ScreenCapture:
    """grab() 返回 BGRA (H, W, 4) 的 numpy 数组。

    region 为绝对屏幕坐标 (left, top, width, height)；None 表示整个显示器。
    """

    def __init__(self, monitor: int = 1, region=None, _mss=None):
        set_dpi_aware()
        self._sct = _mss or _new_mss()
        mons = self._sct.monitors
        idx = monitor if 0 < monitor < len(mons) else 1
        m = mons[idx]
        if region is not None:
            l, t, w, h = [int(v) for v in region]
            self.region = {"left": l, "top": t, "width": w, "height": h}
        else:
            self.region = {"left": m["left"], "top": m["top"], "width": m["width"], "height": m["height"]}

    @property
    def size(self):
        return self.region["width"], self.region["height"]

    def sub(self, x0: int, y0: int, x1: int, y1: int) -> "ScreenCapture":
        """基于当前捕获区域左上角的子区域（x0,y0,x1,y1 为相对当前区域的像素坐标）。"""
        x0 = max(0, min(self.region["width"] - 8, int(x0)))
        y0 = max(0, min(self.region["height"] - 8, int(y0)))
        x1 = max(x0 + 8, min(self.region["width"], int(x1)))
        y1 = max(y0 + 8, min(self.region["height"], int(y1)))
        reg = (self.region["left"] + x0, self.region["top"] + y0, x1 - x0, y1 - y0)
        return ScreenCapture(monitor=1, region=reg, _mss=self._sct)

    def grab(self):
        try:
            return np.asarray(self._sct.grab(self.region))
        except Exception:  # BitBlt 偶尔失败（锁屏/UAC 安全桌面/显示模式切换）→ 交给引擎当作暂时看不到
            return None


class WindowCapture:
    """跟随指定标题的游戏窗口，只抓其客户区（物理像素）。"""

    def __init__(self, title_sub: str):
        set_dpi_aware()
        self.title_sub = title_sub
        self._sct = _new_mss()
        self.hwnd, self.title = find_window(title_sub)
        if not self.hwnd:
            raise RuntimeError(f"找不到标题包含 {title_sub!r} 的可见窗口")

    def _region(self):
        wr = wintypes.RECT()
        _USER32.GetClientRect(ctypes.c_void_p(self.hwnd), ctypes.byref(wr))
        w, h = wr.right - wr.left, wr.bottom - wr.top
        pt = wintypes.POINT(0, 0)
        _USER32.ClientToScreen(ctypes.c_void_p(self.hwnd), ctypes.byref(pt))
        return {"left": pt.x, "top": pt.y, "width": w, "height": h}

    @property
    def size(self):
        r = self._region()
        return r["width"], r["height"]

    def is_foreground(self) -> bool:
        return root_hwnd(foreground_hwnd()) == root_hwnd(self.hwnd)

    def alive(self) -> bool:
        return bool(_USER32.IsWindow(ctypes.c_void_p(self.hwnd)))

    def activate(self) -> bool:
        """把游戏窗口拉到前台（从管理员控制台启动时，控制台会抢焦点，需要抢回来）。"""
        _USER32.ShowWindow(ctypes.c_void_p(self.hwnd), 9)  # SW_RESTORE
        _USER32.SetForegroundWindow(ctypes.c_void_p(self.hwnd))
        return self.is_foreground()

    def grab(self):
        """返回客户区 BGRA 帧；窗口最小化/不可见时返回 None。"""
        if not self.alive() or _USER32.IsIconic(ctypes.c_void_p(self.hwnd)):
            return None
        r = self._region()
        if r["width"] < 32 or r["height"] < 32:
            return None
        try:
            return np.asarray(self._sct.grab(r))
        except Exception:
            return None

    def grab_roi(self, x0: int, y0: int, x1: int, y1: int):
        """只抓客户区内的子区域（ROI）BGRA 小图，比抓整个客户区快很多；窗口最小化/不可见时返回 None。"""
        if not self.alive() or _USER32.IsIconic(ctypes.c_void_p(self.hwnd)):
            return None
        r = self._region()
        w, h = r["width"], r["height"]
        if w < 32 or h < 32:
            return None
        x0 = max(0, min(w - 8, int(x0)))
        y0 = max(0, min(h - 8, int(y0)))
        x1 = max(x0 + 8, min(w, int(x1)))
        y1 = max(y0 + 8, min(h, int(y1)))
        reg = {"left": r["left"] + x0, "top": r["top"] + y0, "width": x1 - x0, "height": y1 - y0}
        try:
            return np.asarray(self._sct.grab(reg))
        except Exception:
            return None


class WgcCapture:
    """基于 Windows Graphics Capture (windows-capture 库) 的窗口捕获。

    与 WindowCapture 同接口：size / grab_roi / grab / is_foreground / alive / activate / stop。
    特点：
      - 抓的是窗口自身内容（BGRA，含窗口标题栏/边框，内部按客户区裁剪），
        游戏窗口被别的窗口盖住、不在前台时依然能拿到实时画面；
      - 最小化时 DWM 不再合成该窗口，WGC 没有新帧 → grab_roi 返回 None；
      - 后台按键由 PostMessage 完成（见 input_sim.post_key）。
    """

    def __init__(self, title_sub: str, min_interval_ms: int = 25):
        set_dpi_aware()
        from windows_capture import WindowsCapture  # 缺失时抛出异常，由调用方回退 MSS

        self.hwnd, self.title = find_window(title_sub)
        if not self.hwnd:
            raise RuntimeError(f"找不到标题包含 {title_sub!r} 的可见窗口")
        self._buf = None      # 最新一帧整窗 BGRA（拷贝保存，避免底层缓冲复用）
        self._ts = 0.0
        self._closed = False
        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=self.hwnd,
                             minimum_update_interval=int(min_interval_ms))

        @cap.event
        def on_frame_arrived(frame, control):
            try:
                self._buf = frame.frame_buffer.copy()
                self._ts = time.time()
            except Exception:
                pass

        @cap.event
        def on_closed():
            self._closed = True

        self._cap = cap
        self._ctl = cap.start_free_threaded()
        # 等首帧（WGC 首帧通常 0.1~0.3s 到达）；窗口最小化时可能等不到，超时后由 grab_roi 返回 None
        t0 = time.time()
        while self._buf is None and not self._closed and time.time() - t0 < 1.2:
            time.sleep(0.01)

    # ---- 与 WindowCapture 对齐的几何/状态接口 ----
    def _client_size(self):
        wr = wintypes.RECT()
        _USER32.GetClientRect(ctypes.c_void_p(self.hwnd), ctypes.byref(wr))
        return wr.right - wr.left, wr.bottom - wr.top

    @property
    def size(self):
        return self._client_size()

    def is_foreground(self) -> bool:
        return root_hwnd(foreground_hwnd()) == root_hwnd(self.hwnd)

    def alive(self) -> bool:
        return (not self._closed) and bool(_USER32.IsWindow(ctypes.c_void_p(self.hwnd)))

    def activate(self) -> bool:
        _USER32.ShowWindow(ctypes.c_void_p(self.hwnd), 9)  # SW_RESTORE
        _USER32.SetForegroundWindow(ctypes.c_void_p(self.hwnd))
        return self.is_foreground()

    def stop(self):
        try:
            self._ctl.stop()
            self._ctl.wait()
        except Exception:
            pass
        self._closed = True

    def _client_crop(self):
        """从最新整窗帧里裁出客户区；不可用时返回 None。"""
        if self._closed or self._buf is None:
            return None
        if not _USER32.IsWindow(ctypes.c_void_p(self.hwnd)):
            return None
        if _USER32.IsIconic(ctypes.c_void_p(self.hwnd)):
            return None
        cw, ch = self._client_size()
        if cw < 32 or ch < 32:
            return None
        buf = self._buf
        h, w = buf.shape[:2]
        ox = (w - cw) // 2
        oy = h - ch - ox
        if ox < 0 or oy < 0 or ox + cw > w or oy + ch > h:
            ox = oy = 0  # 无边框全屏：整窗即客户区
        return buf, ox, oy, cw, ch

    def grab(self):
        r = self._client_crop()
        if r is None:
            return None
        buf, ox, oy, cw, ch = r
        return np.ascontiguousarray(buf[oy:oy + ch, ox:ox + cw])

    def grab_roi(self, x0: int, y0: int, x1: int, y1: int):
        r = self._client_crop()
        if r is None:
            return None
        buf, ox, oy, cw, ch = r
        x0 = max(0, min(cw - 8, int(x0)))
        y0 = max(0, min(ch - 8, int(y0)))
        x1 = max(x0 + 8, min(cw, int(x1)))
        y1 = max(y0 + 8, min(ch, int(y1)))
        return np.ascontiguousarray(buf[oy + y0:oy + y1, ox + x0:ox + x1])
