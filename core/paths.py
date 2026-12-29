"""路径解析：同时支持「源码运行」和「PyInstaller 打包 (frozen)」两种形态。

- 源码运行：项目根目录既是资源目录也是可写目录。
- PyInstaller onefile 打包后：
    * 可写目录 app_dir()  = exe 所在目录（ui_config.json / logs / 录制文件都放这里，绿色免安装）
    * 资源目录 resource_dir() = 临时解包目录 sys._MEIPASS（templates / assets 只读资源）
"""
from __future__ import annotations

import os
import sys


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打包后的 exe 里。"""
    return bool(getattr(sys, "frozen", False))


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_dir() -> str:
    """可写目录：配置、日志、录制输出都放这里。"""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return _project_root()


def resource_dir() -> str:
    """只读资源目录：templates/、assets/ 等随程序分发的文件。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return meipass
        return os.path.dirname(os.path.abspath(sys.executable))
    return _project_root()


def default_templates() -> str:
    return os.path.join(resource_dir(), "templates")


def default_icon() -> str:
    return os.path.join(resource_dir(), "assets", "app.ico")


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path
