"""模拟按键：用 pydirectinput 发送扫描码 (SendInput + KEYEVENTF_SCANCODE)，
对大多数 PC 游戏（DirectInput / RawInput）有效。游戏需保持在前台，脚本建议以管理员身份运行。"""
from __future__ import annotations

import time


class KeyPresser:
    def __init__(self, key: str = "f", hold: float = 0.04):
        import pydirectinput

        pydirectinput.PAUSE = 0.0      # 去掉库自带的调用间停顿
        pydirectinput.FAILSAFE = False
        self._pdi = pydirectinput
        self.key = key
        self.hold = float(hold)
        self.count = 0

    def press(self, key: str = None) -> None:
        """按一下某个键（默认构造时的 key）；hold 为按下保持时长。"""
        k = self.key if key is None else key
        self._pdi.keyDown(k)
        time.sleep(self.hold)
        self._pdi.keyUp(k)
        self.count += 1


def post_key(hwnd: int, key: str) -> bool:
    """向指定窗口直接投递 WM_KEYDOWN / WM_KEYUP（不需要该窗口在前台）。

    返回是否投递成功。注意：Windows 的 UIPI 限制——普通权限进程无法给管理员权限窗口投递消息，
    所以脚本需要和目标窗口同为管理员（或更高）权限；另外部分游戏只读 RawInput，会忽略窗口消息。
    """
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.PostMessageW.restype = wintypes.BOOL
    if len(key) != 1:
        return False
    vk = ord(key.upper())
    sc = int(u.MapVirtualKeyW(vk, 0)) & 0xFF
    lp_down = 1 | (sc << 16)
    lp_up = 1 | (sc << 16) | (1 << 30) | (1 << 31)
    ok1 = u.PostMessageW(ctypes.c_void_p(hwnd), 0x0100, vk, lp_down)
    time.sleep(0.03)
    ok2 = u.PostMessageW(ctypes.c_void_p(hwnd), 0x0101, vk, lp_up)
    return bool(ok1 and ok2)
