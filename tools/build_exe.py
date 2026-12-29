"""一键打包 PeachGet.exe（PyInstaller onefile）并可选组装 Release 资产。

用法（在项目根目录执行）:
  python tools/build_exe.py              # 只打包 GUI exe -> dist/PeachGet.exe，并跑自检
  python tools/build_exe.py --release    # 额外生成 dist/release/ 下的重命名 exe、bat 与绿色版 zip

产物：
  dist/PeachGet.exe                             单文件 GUI（无控制台窗口）
  dist/release/PeachGet-v{ver}-win64.exe        直接供 GitHub Release 上传
  dist/release/PeachGet-v{ver}-win64.zip        便携包：PeachGet.exe + PeachGet.bat + README + LICENSE
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.version import APP_VERSION, REPO_URL  # noqa: E402

NAME = "PeachGet"
ICON = os.path.join(ROOT, "assets", "app.ico")
BUILD_DIR = os.path.join(ROOT, "build")
DIST_DIR = os.path.join(ROOT, "dist")

LAUNCHER_BAT = r"""@echo off
setlocal
cd /d "%~dp0"
set "EXE=%~dp0PeachGet.exe"
if not exist "%EXE%" goto missing

rem Already elevated? launch directly.
net session >nul 2>&1
if not errorlevel 1 goto launch

rem Ask for UAC elevation (the game runs as administrator, so the helper needs it too).
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%EXE%' -Verb RunAs"
if errorlevel 1 goto launch
exit /b

:launch
start "" "%EXE%" %*
exit /b

:missing
echo PeachGet.exe not found next to this launcher.
echo Download it from {url}/releases
pause
exit /b 1
""".replace("{url}", REPO_URL)


def write_version_info() -> str:
    """生成 PyInstaller 的 Windows 版本资源文件。"""
    parts = [int(x) for x in APP_VERSION.split(".")]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])
    text = f'''# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('080404b0', [
        StringStruct('CompanyName', 'LanKnight'),
        StringStruct('FileDescription', 'PeachGet Auto Collector'),
        StringStruct('FileVersion', '{APP_VERSION}'),
        StringStruct('InternalName', '{NAME}'),
        StringStruct('LegalCopyright', 'MIT License'),
        StringStruct('OriginalFilename', '{NAME}.exe'),
        StringStruct('ProductName', '{NAME}'),
        StringStruct('ProductVersion', '{APP_VERSION}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
'''
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, "version_info.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def run_pyinstaller() -> str:
    version_file = write_version_info()
    exe_path = os.path.join(DIST_DIR, NAME + ".exe")
    if os.path.exists(exe_path):
        os.remove(exe_path)  # 若旧 exe 仍在运行会在此抛错，提示先关闭
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx",
        "--name", NAME,
        "--icon", ICON,
        "--add-data", f"{os.path.join(ROOT, 'templates')}{os.pathsep}templates",
        "--add-data", f"{os.path.join(ROOT, 'assets')}{os.pathsep}assets",
        "--version-file", version_file,
        "--collect-all", "windows_capture",
        "--hidden-import", "pydirectinput",
        "--hidden-import", "mss",
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        "--exclude-module", "scipy",
        "--exclude-module", "pandas",
        "--exclude-module", "PIL",
        "--exclude-module", "IPython",
        "--exclude-module", "pytest",
        "--distpath", DIST_DIR,
        "--workpath", os.path.join(BUILD_DIR, "work"),
        "--specpath", BUILD_DIR,
        "--log-level", "WARN",
        os.path.join(ROOT, "gui.py"),
    ]
    print("[build] PyInstaller 打包中（首次约 1~3 分钟）…", flush=True)
    t0 = time.time()
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode != 0 or not os.path.exists(exe_path):
        raise SystemExit(f"[build] PyInstaller 失败 (code={r.returncode})")
    print(f"[build] 完成 {exe_path}  {os.path.getsize(exe_path) / 1048576:.1f} MB  用时 {time.time() - t0:.1f}s")
    return exe_path


def run_self_check(exe_path: str) -> dict:
    """直接运行打包后的 exe 做自检：模板随包分发 + 检测 6 张标注样本。"""
    out = os.path.join(BUILD_DIR, "selfcheck_exe.json")
    if os.path.exists(out):
        os.remove(out)
    args = [exe_path, "--self-check", out, "--data-dir", os.path.join(ROOT, "data")]
    print("[build] 运行打包后 exe 自检…", flush=True)
    t0 = time.time()
    r = subprocess.run(args, cwd=ROOT, timeout=180)
    if not os.path.exists(out):
        raise SystemExit(f"[build] exe 自检没有产出结果 (exit={r.returncode})")
    with open(out, "r", encoding="utf-8") as f:
        res = json.load(f)
    ds = res.get("dataset", {})
    n_ok = sum(1 for it in ds.get("images", []) if it.get("ok"))
    n_all = len(ds.get("images", []))
    print(f"[build] exe 自检: ok={res.get('ok')} frozen={res.get('frozen')} version={res.get('version')} "
          f"templates={res.get('templates', {}).get('labels')} dataset={n_ok}/{n_all} 用时 {time.time() - t0:.1f}s")
    if not res.get("ok") or not res.get("frozen") or n_ok != n_all or n_all == 0:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        raise SystemExit("[build] exe 自检未通过")
    return res


def make_release(exe_path: str):
    rel_dir = os.path.join(DIST_DIR, "release")
    if os.path.exists(rel_dir):
        shutil.rmtree(rel_dir)
    os.makedirs(rel_dir)
    base = f"{NAME}-v{APP_VERSION}-win64"
    exe_out = os.path.join(rel_dir, base + ".exe")
    shutil.copy2(exe_path, exe_out)
    bat_out = os.path.join(rel_dir, "PeachGet.bat")
    with open(bat_out, "wb") as f:
        f.write(LAUNCHER_BAT.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))

    zip_path = os.path.join(rel_dir, base + ".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(exe_out, f"{NAME}/PeachGet.exe")
        z.write(bat_out, f"{NAME}/PeachGet.bat")
        for extra in ("README.md", "LICENSE"):
            p = os.path.join(ROOT, extra)
            if os.path.exists(p):
                z.write(p, f"{NAME}/{extra}")
    # 删除 release 目录中重复的 exe / bat（保留重命名 exe 与 zip 供上传；bat 已包含在 zip 内）
    os.remove(bat_out)
    print(f"[release] {exe_out}  {os.path.getsize(exe_out) / 1048576:.1f} MB")
    print(f"[release] {zip_path}  {os.path.getsize(zip_path) / 1048576:.1f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", action="store_true", help="同时组装 dist/release/ 下的 Release 资产")
    ap.add_argument("--skip-self-check", action="store_true")
    args = ap.parse_args()
    exe = run_pyinstaller()
    if not args.skip_self_check:
        run_self_check(exe)
    if args.release:
        make_release(exe)
    print("[build] ALL DONE")


if __name__ == "__main__":
    main()
