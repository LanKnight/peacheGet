<p align="center">
  <img src="docs/images/icon.png" width="104" alt="PeachGet icon">
</p>

<h1 align="center">PeachGet · 明日之后自动采集助手</h1>

<p align="center">
  <a href="https://github.com/LanKnight/peacheGet/releases"><img src="https://img.shields.io/github/v/release/LanKnight/peacheGet?color=35d07f&label=release" alt="release"></a>
  <a href="https://github.com/LanKnight/peacheGet/releases"><img src="https://img.shields.io/github/downloads/LanKnight/peacheGet/total?color=f2b84b" alt="downloads"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-5aa9ff" alt="platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white" alt="python">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b95a7" alt="license"></a>
</p>

<p align="center">
  识别屏幕中央的 <code>F 点击采集</code> / <code>F 采集</code> 提示 → 自动按 <code>F</code>；识别「采集中」进度条（进度条缺失时按角色动作/提示消失兜底）避免打断动作；监测左上角饱食度自动进食；支持游戏窗口被遮挡时后台挂机。
</p>

<p align="center">
  <a href="https://github.com/LanKnight/peacheGet/releases/latest"><b>⬇️ 下载最新版 PeachGet.exe</b></a>
</p>

---

## ✨ 功能特性

- 🎯 **两阶段模板匹配**：先定位浅灰 `F` 键帽，再校验右侧文案，同时支持 **`点击采集`** 与 **`采集`** 两种提示；无需训练、无需 OCR，其他 `F xxx` 提示（如 `F 开启`）会被正确拒绝。
- ⏱️ **低延迟**：只抓 ROI 小区域 + 命中后锁定尺度，默认 30 FPS、确认 1 帧，提示出现到按下 `F` 约 **40~70 ms**。
- 🧠 **采集状态识别（三重判定）**：① 读取「采集中」进度条；② 游戏 bug 导致进度条不显示时，用**角色/武器区域的动作幅度**兜底；③ 按 F 后**提示消失**也推定已进入采集。采集中绝不重复按 `F`，采集结束立刻响应下一个目标；按后 0.9s 内没有任何采集迹象才判定“没抢到”并重新武装。
- 🍚 **饱食度自动进食**：每 0.3s 读取左上角黄色饥饿条（满值 150），低于阈值（默认 30）且空闲时先按 `9` 打开右下角**食物小窗**，再按小窗里的 `7` 吃掉对应食物（默认 `9,7`，**可按小窗里食物的位置修改**），避免饿到掉血死亡。
- 🪟 **后台挂机**：WGC（Windows Graphics Capture）抓取窗口自身画面，游戏被浏览器等窗口完全盖住也能识别；后台时用 `PostMessage` 投递按键，不抢焦点（游戏最小化时系统停止渲染，无法挂机）。
- 🖥️ **桌面控制台**：开始 / 暂停 / 停止三大按钮，`F8` 暂停、`F9` 停止（全局热键，游戏在前台也生效）；实时识别预览、分数、饱食度、彩色日志。
- 🎛️ **参数实时生效**：帧率、确认帧数、按后停顿、补按间隔、最小间隔、进食阈值 / 按键、后台模式等都可以在界面里改，自动保存到 `ui_config.json`。
- 📦 **开箱即用**：单文件 `PeachGet.exe`，内置模板与图标，配置 / 日志写在 exe 同目录，绿色免安装；命令行入口 `app.py` 与界面共用同一套引擎。

## 📸 效果截图

**运行界面**（实时识别预览 + 命中徽标 + 分数 + 饱食度 + 彩色日志）：

![控制台运行界面](docs/images/dashboard.png)

**采集状态识别**（识别到「采集中 62%」时绝不会重复按 F，避免打断动作）：

![采集状态识别](docs/images/dashboard-collecting.png)

**识别效果对比**（两种采集提示文案均命中；无提示时不触发）：

![识别效果示例](docs/images/detection-examples.png)

**饱食度（左上角黄色饥饿条）监测与自动进食**：

![饱食度监测](docs/images/hunger-bar.png)

> 截图说明：界面截图使用实机样本（`data/yes2.jpg` 等）回放驱动真实引擎渲染，用于展示各状态下的界面效果。

## 💬 玩家反馈

<p align="center">
  <img src="docs/images/community-feedback.jpg" width="620" alt="游戏内聊天：其他玩家评价脚本">
</p>

> **玩家 A**：他是不是再挂机？
> **玩家 B**：是，点那么快完全点不过。
> **我**：我自己写的脚本不是连点器，摩托车没用，我是学了计算机视觉。

—— 来自游戏内聊天截图（其他玩家昵称已打码处理）

## 🚀 快速开始

### 方式一：下载即用（推荐，无需 Python）

1. 打开 [Releases](https://github.com/LanKnight/peacheGet/releases/latest) 下载 **`PeachGet-v1.0.1-win64.zip`**（或单独下载 `.exe`）。
2. 解压到任意目录，双击 **`PeachGet.bat`**（会自动弹出 UAC 请求管理员权限）；也可以直接右键 `PeachGet.exe` → **以管理员身份运行**。
3. Windows 首次运行未签名程序可能弹出 SmartScreen 蓝色提示：点 **更多信息 → 仍要运行** 即可。
4. 游戏请使用 **窗口化 / 无边框窗口**，**不要最小化**（可以被其他窗口盖住）。

> 为什么要管理员权限？游戏 `lifeafter.exe` 以管理员权限运行，Windows 的 UIPI 机制会静默丢弃普通权限进程发出的模拟按键。普通权限也能打开界面并「仅检测」，界面右上角有一键「以管理员身份重启」。

### 方式二：从源码运行

```bash
git clone https://github.com/LanKnight/peacheGet.git
cd peacheGet
pip install -r requirements.txt

python gui.py              # 图形界面（正式按键需管理员终端；普通终端可先用「仅检测」）
python app.py --dry-run    # 命令行：只检测不按键
```

也可以双击 `run_gui.bat`：它会自动寻找本机 Python、请求管理员权限并启动 `gui.py`。

**环境要求**：Windows 10 / 11 x64；源码运行需 Python 3.10+（本项目使用 3.13 开发）；游戏需运行在窗口化 / 无边框窗口模式。

## 🎮 使用教程

1. **打开游戏**，走到可采集资源旁，直到画面中央出现 `F 采集` / `F 点击采集`。
2. **启动 PeachGet**（管理员权限），确认界面右上角显示：
   - `游戏窗口: 已找到 1440×810`（尺寸随你的窗口大小变化）
   - `管理员 ✓ 可按键`
3. 点击 **▶ 开始采集**。脚本会自动把游戏窗口切到前台，然后按 `F` → 等角色进入采集 → 采集结束立刻响应下一个目标。

**热键**

| 热键 | 作用 |
|---|---|
| `F8` | 暂停 / 继续（全局生效，游戏在前台也可以按） |
| `F9` | 停止（全局生效） |

**界面区域说明**

| 区域 | 说明 |
|---|---|
| 控制卡 | 开始 / 暂停 / 停止按钮，运行状态标签；右侧统计：FPS、已按 F 次数、提示命中率、饱食度（低于阈值变红） |
| 识别预览 | 实时显示 ROI 画面；命中时绿框圈出提示并标注 `命中 点击采集 0.94`；右上角徽标显示 `命中 F 采集` / `采集中 62%`；下方为 `键帽 key / 文字 text / 掩码 masked / 尺度 scale` 四个分数 |
| 检测参数 | 目标帧率、确认帧数、按后停顿、补按间隔、最小间隔、按住时长（修改立即对运行中的引擎生效） |
| 运行选项 | 仅检测不按键、识别「采集中」状态、**角色动作兜底**、自动进食（阈值 / 按键）、后台抓屏、后台按键、录制 ROI 数据 |
| 运行日志 | 彩色区分：按键（绿）/ 状态（蓝）/ 警告（黄）/ 错误（红） |

**挂机建议**

- 想把游戏放到后台做别的事：**保持窗口不最小化**即可，把别的窗口盖在游戏上面也没关系（WGC 后台抓屏）。
- 不要点游戏的最小化按钮：Windows 对最小化窗口会停止 DWM 合成，任何抓屏方式都拿不到新画面。
- 想让脚本真正按键：启动 `PeachGet.bat`（或右键「以管理员身份运行」），或在界面里点「以管理员身份重启」。

## ⚙️ 参数说明

| 参数 | 默认值 | 说明 | 命令行对应 |
|---|---|---|---|
| 目标帧率 | `30` fps | 每秒检测次数；越高响应越快、CPU 占用越高 | `--fps` |
| 确认帧数 | `1` 帧 | 连续命中多少帧才按 F；阈值余量很大，1 帧即可靠 | `--confirm` |
| 按后停顿 | `0.9` s | 按下 F 后先停这么久等角色进入「采集中」，期间绝不再按 F；超时且没有任何采集迹象（无进度条/无动作/提示未消失）才判定没抢到，解除冷却重新武装 | `--retry-interval` |
| 补按间隔 | `0`（关闭） | 0 = 提示出现只按一次，等提示消失后再武装。填正数才会在提示持续可见时每隔 N 秒补按（太小会打断采集动作） | `--repress` |
| 最小间隔 | `3.0` s | 纯时间冷却间隔，**仅在关闭「识别采集中状态」时生效** | `--min-interval` |
| 按住时长 | `0.04` s | F 按下保持时长 | `--hold` |
| 识别「采集中」状态 | 开 | 采集中不按 F；采集结束立即解除冷却；按后 0.9s 未进入采集则判定没抢到 | `--no-collect-state` 关闭 |
| 角色动作兜底 | 开 | 进度条缺失时，按角色/武器区域的动作能量 + 按后提示消失推断是否在采集；不放心可取消勾选 | `--no-action-fallback` 关闭；`--action-th` 固定阈值（0=自适应） |
| 自动进食 | 开 | 饱食度 < 阈值且空闲时，先按开窗键再按小窗里的食物键 | `--no-eat` |
| 进食阈值 | `30` | 满值 150；低于该值进食（对应填充约 15px） | `--eat-threshold` |
| 进食按键 | `9,7` | 依次按下的按键，逗号分隔。默认 `9,7` = 先按 `9` 打开右下角食物小窗，再按小窗里第 `7` 格的食物；请按你小窗里食物对应的键修改（例如常吃的在 8 号位就填 `9,8`） | `--eat-keys` |
| 后台抓屏 | 开 | WGC 抓窗口自身画面，被其他窗口遮挡仍可识别 | `--no-wgc` 关闭 |
| 后台按键 | 开 | 游戏不在前台时用 `PostMessage` 向窗口投递按键；在前台时仍用真实键盘事件 | `--no-background-keys` 关闭 |
| 仅检测不按键 | 关 | dry-run 模式：只识别、打印日志，不发送任何按键（不需要管理员） | `--dry-run` |
| 录制 ROI 数据 | 关 | 把 ROI 小图存到 `logs/rec`，用于复盘或以后训练轻量 CNN | `--record-dir` |

更多命令行参数见 `python app.py --help`（如 `--window ""` 整屏抓取、`--scales 1.0` 固定尺度、`--log-file` 后台运行日志等）。

## 🔍 工作原理

```mermaid
flowchart TD
    subgraph 采集主循环
        A["抓取 ROI 画面<br/>WGC 后台 / 屏幕抓取"] --> B["① 定位 F 键帽<br/>② 校验右侧文案"]
        B -->|未命中| A
        B -->|命中 点击采集 / 采集| C["按下 F<br/>SendInput 或 PostMessage"]
        C --> D{"进入采集中?<br/>① 进度条 ② 角色动作 ③ 提示消失"}
        D -->|是| E["等待采集结束<br/>期间绝不按 F"] --> A
        D -->|0.9s 内都没有：判定没抢到| F["解除冷却，重新武装"] --> A
    end
    subgraph 饱食度守护
        H["每 0.3s 读取左上角饥饿条"] --> I{"饱食度 < 30<br/>且未在采集?"}
        I -->|是| J["先按 9 打开食物小窗<br/>再按小窗里的 7 吃对应食物"] --> H
        I -->|否| H
    end
```

### 1. 两阶段模板匹配（`core/detector.py::PromptDetector`）

- 提示块结构固定：左侧是不透明浅灰圆角 **F 键帽**（基准 34×34px），右侧偏移 `(56, 1)px` 处是白色带深色描边的提示文案。
- **阶段 1**：在 ROI（整帧宽 40%~90%、高 34%~72%）内用键帽模板做 `TM_CCOEFF_NORMED`，取最高分位置。
- **阶段 2**：在键帽右侧固定偏移处取 patch，对每套文案模板（`点击采集`、`采集`）分别计算 `plain`（整块 NCC，允许 ±4px 滑动）和 `masked`（只在模板白色笔画像素上计算 NCC）。
- **命中条件**：任一文案满足 `key ≥ 0.68 且 plain ≥ 0.62 且 masked ≥ 0.38`。实测其他提示（如 `F 开启`）键帽分数可达 0.97，但文字分数仅 0.2~0.3，会被正确拒绝。
- **多尺度**：按帧尺寸推导候选缩放（`W/2560`、`H/1600`、`1.0` 各 ±4%），命中后锁定尺度，负帧只搜一个尺度。
- 新增提示文案只需在 `templates/` 放一张文字模板并在 `templates/meta.json` 的 `texts` 列表加一项。

### 2. 采集状态识别（三重判定，三重防线）

**① 进度条（主）—— `core/detector.py::CollectingDetector`**

角色真正进入采集时，屏幕中央偏下会出现 **「采集中」进度条**——上方白色“采集中”三字，下方橙色实心横条（固定左边缘，填充长度即进度）。检测要求「橙色横条几何形状」与「白色文字」同时成立，避免橙色花叶 / 挥砍特效误触发（两段共 738 帧实机录像中提示帧误报 0 次）。

**② 角色动作兜底（游戏 bug 不显示进度条时）—— `core/detector.py::ActionDetector`**

游戏偶发 bug 时角色已经在采集（角色会浮空旋转挥动武器），但进度条不出现。此时：

- 取角色/武器挥动集中的区域（整帧 **40%~52% 宽、40%~70% 高**），缩到 120px 宽灰度并高斯模糊，与约 **100ms 前**的帧做绝对差，取平均差作为「动作能量」；
- 阈值随静息基线自适应：`threshold = clip(1.5 × 静息基线 + 5.5, 15, 45)`，静息帧慢速更新基线、动作帧冻结基线；
- 0.4s 内至少 **3 帧**超过阈值才判定「动作中」，并用 **0.4s 保持**桥接连续挥动之间的短暂间隙；连续动作超过 **6s** 视为误判自动恢复按键；
- 用 476 帧实机录像（4 段完整采集 + 提示待机）标定：采集期间动作判定稳定生效，**提示可见待机帧 0 次误触发**。

**③ 按 F 后提示消失推断**

按下 F 后若提示连续消失 3 帧（约 0.1s），即推定角色已进入采集（不依赖进度条），直到提示重新出现或超过 6s。若这次“采集中”不足 0.9s 就结束（例如提示闪烁），仍会等满按后停顿再按，避免双击打断。

三路任一成立即视为采集中（日志会标明来源：`[进度条]` / `[角色动作]` / `[提示消失]`，GUI 徽标显示 `采集中 62%` / `采集中 · 动作`）。三路都没有、且按后 0.9s 观察窗结束 → 判定没抢到，立即解除冷却重新武装。关闭界面「角色动作兜底」或 `--no-action-fallback` 可回到只用进度条 + 提示消失推断。

### 3. 饱食度监测与自动进食（`core/detector.py::HungerMeter`）

左上角黄色饱食度条满值 150，容器 75px 宽（基准 1440×810 客户区）。直接读取黄色填充长度按比例换算数值，每 0.3s 采样一次（约 1ms），不依赖 OCR；实测误差约 ±1~2。UI 缩放会跟随提示命中时的真实尺度自动校准。

当饱食度低于阈值（默认 30）且当前不处于采集、距上次按 F 超过 0.35s 时，脚本按顺序发送按键：先按 `9` 打开右下角的**食物小窗**，间隔 0.2s 后按小窗里的 `7`，吃掉小窗第 7 格那份食物，冷却 3s 后再判断。

默认的 `9,7` 不是固定键位：`9` 是打开小窗的入口（快捷栏第 9 格），`7` 是小窗里那份食物对应的按键（**不是**快捷栏第 7 格）。请按你小窗里食物实际所在的位置修改「自动进食 → 按键」，例如小窗里第 8 格是你要吃的食物就填 `9,8`。

![进食按键说明：先按 9 打开食物小窗，再按小窗里的 7 吃食物](docs/images/eat-hotkeys.png)

### 4. 后台抓屏与后台按键（`core/capture.py::WgcCapture`、`core/input_sim.py::post_key`）

- **WGC 后台抓屏**：通过 `windows-capture` 捕获窗口自身内容，自动按标题栏 / 边框裁回客户区；窗口被遮挡 / 不在前台仍然有效。`windows-capture` 缺失或初始化失败时自动退回 MSS 屏幕抓取。
- **窗口匹配防误抓**：优先匹配游戏进程 `lifeafter.exe`，并排除浏览器 / 终端 / 编辑器 / 本程序自身等窗口（浏览器打开本仓库页面时标题也含「明日之后」，不会被误当成游戏）。
- **后台按键**：游戏在前台时用 `pydirectinput` 发送扫描码（SendInput）；不在前台时用 `PostMessage` 发送 `WM_KEYDOWN / WM_KEYUP`（含扫描码）到游戏窗口，不抢焦点。日志中会带 `[后台投递]` 标记。
- **最小化的限制**：窗口最小化后 Windows 会停止 DWM 合成，WGC 与 GDI 都拿不到新帧，因此最小化无法挂机（系统机制）。

### 5. 性能

- 窗口模式只抓 ROI 小区域（1440×810 窗口下 720×276，约 9ms）；
- 尺度锁定后负帧只做 1 次匹配（约 3.5ms，原来需遍历 9 个尺度约 40ms）；连续 150 帧未命中自动解锁重扫；
- 实测 1440×810 循环稳定约 30 FPS，被遮挡的后台模式同样约 30 FPS。

## ❓ 常见问题

<details>
<summary><b>按 F 没有反应 / 提示“普通权限 · 按键会被系统拦截”</b></summary>

需要以管理员权限运行（游戏 `lifeafter.exe` 是管理员进程）。用 `PeachGet.bat` 启动，或在界面点「以管理员身份重启」，右键 `PeachGet.exe` → 以管理员身份运行。普通权限下仅「仅检测不按键」模式可用。
</details>

<details>
<summary><b>游戏最小化后还能挂机吗？</b></summary>

不能。窗口最小化后系统停止渲染该窗口，抓不到画面。保持窗口化、不最小化即可；被其他窗口盖住或切到后台时仍可识别（后台抓屏默认开启），按键走窗口消息投递（后台按键默认开启，若发现游戏不响应可关闭该项并让游戏保持前台）。
</details>

<details>
<summary><b>Windows 提示“已保护你的电脑” / 杀毒软件报毒</b></summary>

exe 由 PyInstaller 打包且未购买代码签名证书，SmartScreen 可能拦截：点「更多信息」→「仍要运行」。如果杀毒软件误报，将程序目录加入信任区，或直接从源码运行（`python gui.py`）。Release 资产均由本仓库源码通过 `tools/build_exe.py --release` 构建（exe 内置打包后自检），可自行核对源码或从源码重新打包。
</details>

<details>
<summary><b>为什么提示“游戏窗口: 未找到「明日之后」”？</b></summary>

先打开游戏并登录到游戏内画面（不要停留在启动器）；窗口标题需要包含「明日之后」。游戏关闭时界面会显示未找到，重新打开后 2 秒内自动变为「已找到 宽×高」。脚本优先匹配 `lifeafter.exe` 进程，浏览器里打开本仓库页面等标题含「明日之后」的窗口不会被误抓。
</details>

<details>
<summary><b>某类资源不触发 / 采集时没有「采集中」进度条</b></summary>

- 如果游戏里还有第三种采集提示文案（除 `点击采集` / `采集` 之外，如 `全部采集`、`长按采集`），截一张带提示的画面提 Issue，加一个文字模板即可。
- 游戏 bug 导致采集时没有「采集中」进度条：v1.0.1 起已内置**角色动作兜底**与**按后提示消失推断**，通常无需设置即可正常工作。
- 如果仍出现「采集中被重复按 F 打断」或「待机时被误判成采集中（按 F 变慢）」：可在「运行选项」取消勾选「角色动作兜底」，或用命令行 `--action-th 25`（调高阈值减少误报，如 22~35） / `--action-th 12`（调低提高召回，如 12~16）微调；未抢到重试的日志里会打印 `动作能量 / 阈值 / 静息基线`，可据此反馈。
</details>

<details>
<summary><b>为什么采集动作被反复打断 / 角色卡在原地？</b></summary>

「补按间隔」默认是 `0`（关闭），表示提示出现时只按一次。若手动填了很小的补按间隔，会在采集动作进行中再次按 F 打断动作；保持默认关闭即可。若角色没抢到（按后 0.9s 内没进入采集），脚本会自动重新武装。
</details>

<details>
<summary><b>为什么吃东西按的是 9 和 7？我的食物不在这些格子怎么办？</b></summary>

因为作者的食物盒放在快捷栏第 9 格，按 `9` 会弹出**食物小窗**，小窗里第 7 格是常吃的那份食物（数量很多那份），所以默认填 `9,7`：先按 `9` 开窗，再按小窗里的 `7`。

小窗里的按键不是快捷栏格位：你要吃的食物在小窗哪个键，就填 `9,那个键`，比如 `9,8`。如果食物直接放在快捷栏、不需要开窗，就只填那一个键，如 `8`。
在界面「运行选项」→「自动进食」下面修改「阈值」和「食物键」，修改即时生效并写入 `ui_config.json`；命令行对应 `--eat-keys 9,8` / `--eat-threshold 30`。
</details>

<details>
<summary><b>不同分辨率 / 全屏能用吗？</b></summary>

支持。检测器按帧尺寸自动推导候选缩放；2560×1600、1440×810 以及压缩后的 1440×810 截图都验证过。游戏请使用「窗口化 / 无边框窗口」，独占全屏下 GDI/部分抓屏方式可能黑屏。
</details>

<details>
<summary><b>配置文件、日志、录制文件在哪里？</b></summary>

都在程序同目录（exe 所在目录，或源码根目录）：`ui_config.json`（参数）、`logs/gui_crash.log`（界面崩溃堆栈）、`logs/launcher.log`（bat 启动日志）、`logs/rec/`（开启录制时）。
</details>

<details>
<summary><b>如何反馈问题？</b></summary>

提 Issue 时请附上：游戏分辨率 / 窗口模式、界面截图（含分数与日志）、相关资源名称，最好附一张出现提示时的游戏截图。也可以用 `PeachGet.exe --self-check out.json --data-dir 你的截图目录` 生成自检结果。
</details>

## 📊 验证结果

`python tools/validate.py --stress`：

| 文件 | 尺寸 | 标签 | 结果 | key | plain | masked | scale |
|---|---|---|---|---|---|---|---|
| no1.jpg | 2560×1600 | no | no | 0.497 | 0.194 | 0.327 | 1.040 |
| no2.jpg | 2560×1600 | no | no | 0.513 | 0.222 | 0.230 | 0.960 |
| no3.jpg | 1440×810 | no | no | 0.523 | 0.285 | 0.422 | 0.506 |
| yes1.jpg | 2560×1600 | yes | YES（点击采集） | 1.000 | 1.000 | 1.000 | 1.000 |
| yes2.jpg | 1440×810 | yes | YES（点击采集） | 0.862 | 0.936 | 0.949 | 0.562 |
| yes3.jpg | 1440×810 | yes | YES（采集） | 0.882 | 0.953 | 0.893 | 0.562 |

- 标注截图 **6/6** 正确；亮度 / gamma / 模糊 / JPEG q30 / 噪声 / 0.5x~1.1x 缩放共 **48 项扰动 48/48** 通过。
- 实机（窗口 1440×810）：`F 点击采集` 39/39 帧命中；`F 采集` 17/17 帧命中；`F 开启` 被文字校验拒绝（key=0.97 / text=0.26）。
- 实机 476 帧采集/待机录像标定：动作兜底在 4 段完整采集中持续生效，提示可见待机帧 0 次误报；回放测试覆盖「提示可见+无进度条」「提示消失+无进度条」「没抢到重试」「正常进度条」四种场景，全部通过。
- 打包后的 `PeachGet.exe` 会执行 `--self-check`：模板随包分发、依赖完整、6 张标注样本全过（`frozen=True`）。

## 📁 项目结构

```
peacheGet/
├─ PeachGet.bat (Release 附带)  一键提权启动 exe
├─ gui.py                       PyQt6 桌面控制台入口
├─ app.py                       命令行入口（与界面共用引擎）
├─ run_gui.bat                  源码运行的启动脚本（自动找 Python + 请求管理员）
├─ core/
│  ├─ engine.py                 CollectEngine：抓屏→检测→状态机→按键→进食
│  ├─ detector.py               PromptDetector / CollectingDetector / HungerMeter
│  ├─ capture.py                WgcCapture（后台）/ WindowCapture / ScreenCapture
│  ├─ input_sim.py              pydirectinput 扫描码 + PostMessage 后台按键
│  ├─ paths.py                  源码 / 打包（frozen）路径解析
│  ├─ selfcheck.py              --self-check 自检
│  └─ version.py                版本号与仓库地址
├─ templates/                   模板与 meta.json（keycap / text / text_collect / collect_text + 几何配置）
├─ data/                       标注截图（yes=出现提示，no=未出现）
├─ docs/images/                 README 截图与配图
├─ assets/app.ico               应用图标
├─ tools/
│  ├─ build_exe.py              一键 PyInstaller 打包 + 自检 + 组装 Release 资产
│  ├─ build_templates.py        从标注截图重建模板
│  ├─ validate.py               离线验证 + 48 项扰动压力测试
│  └─ fix_bats.py               把 .bat 转成 CRLF 并重建图标
├─ docs/ci/                     可选 GitHub Actions 工作流模板（CI / Release；默认不启用，见 docs/ci/README.md）
├─ CHANGELOG.md                 更新日志
├─ requirements.txt             运行依赖
└─ requirements-dev.txt         开发 / 打包依赖（含 PyInstaller）
```

## 🛠 开发与打包

```bash
pip install -r requirements-dev.txt

python tools/validate.py --stress       # 离线验证：6 张标注图 + 48 项扰动
python gui.py --self-check out.json     # 环境自检：模板 / 依赖 / 标注样本
python tools/build_templates.py         # 从 data/yes1.jpg 重建模板（改了模板后运行）
python tools/build_exe.py               # 打包 dist/PeachGet.exe 并自动运行自检
python tools/build_exe.py --release     # 额外生成 dist/release/ 下的重命名 exe 和绿色版 zip
```

发布新版本：

```bash
# 1. 修改 core/version.py 的 APP_VERSION，以及 CHANGELOG.md
# 2. 本地打包并自检，生成 dist/release/ 下的 exe 与 zip
python tools/build_exe.py --release
# 3. 提交并打 tag 推送；把 dist/release/ 里的 exe 和 zip 上传到对应 GitHub Release 即可
git tag v1.0.2
git push origin main --tags
```

> GitHub Actions 不是必须的：`docs/ci/` 里放了 CI / Release 工作流模板，等账号 Actions 可用后按 `docs/ci/README.md` 启用，就能在推 tag 时自动打包发布；当前发布流程不依赖它。

> 改了 `.bat` 文件后运行一次 `python tools/fix_bats.py`：Windows 批处理必须是 CRLF 行尾，LF 行尾会导致双击闪退。

## 📄 更新日志

见 [CHANGELOG.md](CHANGELOG.md)。当前版本 **v1.0.1**（2026-12-29）。

## ⚠️ 免责声明

本项目仅供计算机视觉学习、自动化技术交流与个人游戏辅助研究使用，**请勿用于商业用途或破坏游戏公平性**。使用脚本可能违反游戏用户协议并带来账号封禁风险，请自行评估并承担相应后果；开发者不对任何账号处罚或损失负责。游戏画面、名称等版权归其各自权利人所有。

如果这个项目对你有帮助，欢迎点一个 ⭐ Star 支持一下！
