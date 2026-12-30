"""明日之后「F 点击采集」自动采集脚本 —— 命令行入口（逻辑在 core/engine.py）。

热键: F8 暂停/继续, F9 停止并退出（全局生效，无需切窗口）
安全: 正式模式下若游戏窗口不在前台，不会发送按键（避免 F 敲到别的程序里）
需要管理员权限: 游戏 lifeafter.exe 是管理员进程，普通权限下 Windows 会拦截模拟按键。

示例:
  python app.py --dry-run                  # 只检测不按键（不需要管理员）
  python app.py                            # 正式运行（需管理员，或用 run_admin.bat）
  python app.py --window ""                # 忽略窗口，按整屏抓取
"""
from __future__ import annotations

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from core.engine import CollectEngine, EngineConfig  # noqa: E402
from core.paths import default_templates  # noqa: E402


def parse_args():
    ap = argparse.ArgumentParser(description="F 点击采集 自动脚本")
    ap.add_argument("--templates", default=default_templates())
    ap.add_argument("--window", default="明日之后",
                    help="按标题子串跟随游戏窗口客户区；传空字符串 '' 则抓整屏")
    ap.add_argument("--monitor", type=int, default=1, help="整屏模式下的 mss 显示器编号，主屏为 1")
    ap.add_argument("--region", nargs=4, type=int, default=None,
                    metavar=("LEFT", "TOP", "WIDTH", "HEIGHT"), help="整屏模式下只抓指定屏幕区域")
    ap.add_argument("--roi", nargs=4, type=float, default=[0.40, 0.34, 0.90, 0.68],
                    metavar=("X0", "Y0", "X1", "Y1"), help="画面内搜索提示的相对区域")
    ap.add_argument("--key-th", type=float, default=0.68)
    ap.add_argument("--text-th", type=float, default=0.62)
    ap.add_argument("--masked-th", type=float, default=0.38)
    ap.add_argument("--scales", nargs="+", type=float, default=None,
                    help="候选缩放；默认自动推导。已知原生分辨率时可传 --scales 1.0 提速")
    ap.add_argument("--fps", type=float, default=30.0, help="目标检测帧率")
    ap.add_argument("--confirm", type=int, default=1, help="连续命中多少帧才触发按键（默认 1，最快）")
    ap.add_argument("--release", type=int, default=2, help="连续未命中多少帧后才重新武装（可再次触发）")
    ap.add_argument("--min-interval", type=float, default=3.0,
                    help="纯时间冷却间隔(秒)，仅 --no-collect-state 时生效（默认 3.0）")
    ap.add_argument("--no-collect-state", action="store_true",
                    help="关闭『采集中』进度条识别，改用纯时间冷却（min_interval）")
    ap.add_argument("--retry-interval", type=float, default=0.9,
                    help="按 F 后停顿观察『采集中』的窗口(秒)：期间绝不重复按；到时仍没进入才判没抢到（默认 0.9）")
    ap.add_argument("--no-wgc", action="store_true", help="关闭 WGC 后台抓屏，改用屏幕抓取（必须窗口可见）")
    ap.add_argument("--no-background-keys", action="store_true", help="关闭后台按键(PostMessage)，仅游戏在前台时按键")
    ap.add_argument("--no-action-fallback", action="store_true",
                    help="关闭角色动作兜底（进度条缺失时不再按动作/提示消失判断采集中）")
    ap.add_argument("--action-th", type=float, default=0.0,
                    help="角色动作能量阈值（0=自适应，默认；动作识别误报可调高到 30~40，漏判可调低到 16~20）")
    ap.add_argument("--no-eat", action="store_true", help="关闭饱食度自动进食")
    ap.add_argument("--eat-threshold", type=float, default=30.0, help="饱食度低于此值时进食（满值 150，默认 30）")
    ap.add_argument("--eat-keys", default="9,7", help="进食依次按下的按键，逗号分隔（默认 9,7：先按 9 打开食物小窗，再按小窗里的 7）")
    ap.add_argument("--repress", type=float, default=0.0,
                    help="补按间隔(秒)，默认 0=关闭：提示出现时只按一次，提示消失后才重新武装；"
                         "设正数则提示持续可见时每隔该秒数补按（太短会打断采集动作，慎用）")
    ap.add_argument("--hold", type=float, default=0.04, help="按键按下保持时长(秒)")
    ap.add_argument("--key", default="f")
    ap.add_argument("--dry-run", action="store_true", help="只检测并打印，不真正按键")
    ap.add_argument("--ignore-focus", action="store_true", help="正式模式下游戏不在前台也发送按键")
    ap.add_argument("--record-dir", default=None, help="把每次检测的 ROI 彩色小图存盘（积累 CNN 数据 / 复盘）")
    ap.add_argument("--record-interval", type=float, default=0.25)
    ap.add_argument("--stats-interval", type=float, default=10.0, help="多少秒打印一次 FPS 统计")
    ap.add_argument("--max-seconds", type=float, default=0.0, help="运行多少秒后自动退出，0 为不限制")
    ap.add_argument("--log-file", default=None, help="同时把日志追加写到文件（配 pythonw 后台运行时用）")
    return ap.parse_args()


def _install_print(log_path):
    os.makedirs(os.path.dirname(os.path.abspath(log_path)) or ".", exist_ok=True)
    logf = open(log_path, "a", encoding="utf-8", buffering=1)
    stdout = sys.stdout

    def _print(*a, sep=" ", end="\n"):
        s = sep.join(str(x) for x in a) + end
        try:
            logf.write(s)
            logf.flush()
        except Exception:
            pass
        try:
            stdout.write(s)
            stdout.flush()
        except Exception:
            pass

    return _print


def main():
    args = parse_args()
    if args.log_file:
        print = _install_print(args.log_file)  # noqa: A001
    else:
        import builtins

        def print(*a, **k):  # noqa: A001
            builtins.print(*a, **k)

    cfg = EngineConfig(
        templates=args.templates, window=args.window, monitor=args.monitor, region=tuple(args.region) if args.region else None,
        roi=tuple(args.roi), key_th=args.key_th, text_th=args.text_th, masked_th=args.masked_th,
        scales=tuple(args.scales) if args.scales else None, fps=args.fps, confirm=args.confirm, release=args.release,
        min_interval=args.min_interval, repress=args.repress, hold=args.hold, key=args.key, dry_run=args.dry_run,
        ignore_focus=args.ignore_focus, record_dir=args.record_dir, record_interval=args.record_interval,
        use_collect_state=(not args.no_collect_state), retry_interval=args.retry_interval,
        use_wgc=(not args.no_wgc), background_keys=(not args.no_background_keys),
        action_fallback=(not args.no_action_fallback), action_th=args.action_th,
        eat_enabled=(not args.no_eat), eat_threshold=args.eat_threshold, eat_keys=args.eat_keys,
        stats_interval=args.stats_interval,
    )

    def on_log(text, level):
        print(text)

    def on_stats(s):
        print(f"[{time.strftime('%H:%M:%S')}] stats: {s['fps']:.1f} fps | hit frames {s['hits']}/{s['frames']} | "
              f"presses {s['presses']} | last key={s['key']:.3f} text={s['text']:.3f} masked={s['masked']:.3f} "
              f"scale={s['scale']:.3f}")

    eng = CollectEngine(cfg, on_log=on_log, on_stats=on_stats)
    print("[init] 启动中…")
    eng.start()
    t0 = time.perf_counter()
    try:
        while eng.is_alive():
            time.sleep(0.1)
            if args.max_seconds > 0 and time.perf_counter() - t0 >= args.max_seconds:
                eng.stop()
    except KeyboardInterrupt:
        print("\n[ctrl-c] 停止中…")
        eng.stop()
    eng.join(timeout=3.0)
    print("[done] 已退出")


if __name__ == "__main__":
    main()
