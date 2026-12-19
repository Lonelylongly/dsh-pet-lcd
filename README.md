# dsh-pet-lcd

把桌宠的工作状态实时投到 **联力隐流一代（HydroShift LCD 480×480）** 水冷屏上的 DSH 伴随插件。

> 首次安装后需要**重启一次 DSH NEXT**（插件管理器显示 `restart-required / package-moved`），
> 重启后 `index.js` 才会加载并开始更新 `state.json`。

- **DSH 宿主插件（index.js）**：旁听 `session/event`，把 `thinking / working / result / waiting / success / error` 写进
  `%USERPROFILE%\.dsh\dsh-pet-lcd\state.json`。不直接碰 HID。
- **提权推流助手（helper/lcd_helper.py）**：读取状态文件，把对应的 480×480 动画以 15 fps 通过 USB HID 的 B 报告送给泵头屏幕。
- **启动包装（tools/lcd_mode.ps1）**：临时停掉 `LConnectServiceWatcher` / `LConnectService`（它们否则会持续推旧 GIF 抢屏），
  结束后在 `finally` 里恢复启动。**不发送任何风扇 / 水泵 / RGB 命令。**

## 用法

### 图形界面（推荐）

双击工作区根目录的 `桌宠水冷屏.exe`（或插件内的 `tools\DSH-Pet-LCD.exe`，两者相同），UAC 点「是」。

- 窗口会实时显示：水冷屏是否在推流、当前桌宠状态（待机呼吸 / 思考冒泡 / 忙碌点按 / …）。
- **开启水冷屏**：启动推流；**关闭并恢复 L-Connect**：停止推流并恢复服务。
- 最小化窗口不会停止推流；直接关闭窗口会先询问，确认后自动停止并恢复 L-Connect。
- 底部「最小化时收起到系统托盘」默认勾选（选择会记住）：点最小化按钮后窗口收起到右下角托盘，不会停止推流；**单击或双击**托盘图标即可恢复窗口，右键托盘图标可打开窗口、开启/关闭水冷屏或退出。取消勾选则恢复 Windows 默认的任务栏最小化。如果窗口已隐藏在托盘，再次双击桌面快捷方式也会直接唤起已有窗口。
- 底部「开机自启动（登录后启动并收起到托盘）」：勾选后会创建一个登录触发的 Windows 计划任务 `DSH-Pet-LCD-AutoStart`，登录 Windows 时以管理员权限启动控制软件并收起到托盘（不弹 UAC）。**不会自动开启水冷屏推流**，需要时从右下角托盘图标右键选择「开启水冷屏」；取消勾选会删除该计划任务。
- 桌面已创建快捷方式「桌宠水冷屏」，直接双击即可。
- 图形界面和推流脚本都带单实例保护：多开只会提示已在运行，不会出现两个推流抢屏。
- 源码在 `tools\gui\Program.cs`；`tools\build_gui.ps1` 可用系统自带的 .NET Framework `csc.exe` 重新编译。

### 命令行（备用）

1. 确认 L-Connect 3 能正常控制水冷屏，然后关闭 L-Connect 3 主界面（后台服务可由助手临时接管）。
2. 双击 `tools\lcd_on.cmd`，在 UAC 弹窗点「是」。
   - 助手会停 L-Connect 服务 → 推流 → 退出时自动恢复 L-Connect 服务。
   - 默认一直播，直到双击 `tools\lcd_stop.cmd`（写一个 stop 文件，推流会在下一帧内退出并恢复服务）。
   - 也可以传时长：`powershell -ExecutionPolicy Bypass -File tools\lcd_mode.ps1 -DurationSec 30`（需管理员 PowerShell）。
3. 想看状态/最近日志：双击 `tools\lcd_status.cmd`。
4. 如果异常中断，双击 `tools\restore_lconnect.cmd` 可强制恢复 L-Connect 服务。

状态映射（与 dsh-pet 的 workStatus 一致）：

![七种工作状态的 480×480 画面](docs/preview_states.png)

| 状态 | 触发 | 动画 |
|---|---|---|
| idle | 无会话活动 / 终态窗口结束 | 待机呼吸休闲 |
| thinking | turn/start | 工作状态-思考冒泡 |
| working | tool/call | 工作状态-忙碌点按 |
| result | tool/result | 工作状态-清点归档 |
| waiting | approval/asked、ask_user_question | 工作状态-原地踱步张望 |
| success | turn/end completed（显示 6 秒） | 工作状态-雀跃庆祝 |
| error | turn/end error/max-tokens/timeout（显示 8 秒） | 工作状态-垂头叹气冒汗 |

时长可在 `cordis.patch.yml` 的 `config.successHoldMs` / `errorHoldMs` 调整。

## 安全与已知限制

- 以上流程是逆向协议（参考 MIT 许可的 [lian-li-linux](https://github.com/emircal/lian-li-linux)），并非联力官方 API；固件/机型不同可能有差异。
- 本机实测对象：HydroShift LCD（VID 0x0416 / PID 0x7398），固件 V3.0C.013（version 1.3），L-Connect 3 v2.1.17。
- **推流期间 L-Connect 服务会暂停**：水泵/风扇此时交回硬件默认策略，L-Connect 曲线和监控不生效。请不要在高温负载、无人看管时长期开着；
  停止推流（lcd_stop）后会恢复服务。助手从不写风扇/水泵命令。
- 这台机器的屏幕面板物理方向偏了 90°，L-Connect 里保存的 `ScreenRotation=3`；助手发送 `rotation=0` 并使用
  `assets/states_ccw90`（把画面预逆时针旋转 90°）来得到正向画面。换机器/换安装方向时，用 `tools/build_assets.py` +
  `tools/make_rotated_assets.py` 重新生成资产，或改 `lcd_mode.ps1 -AssetsDir`。
- 这是 PoC：状态映射是 dsh-pet 的简化版（没有多会话优先级、goal 续跑轮、自动轮静默等全部细节）。
- 状态文件默认在 `%USERPROFILE%\.dsh\dsh-pet-lcd\`，日志在 `lcd_mode.log`，状态在 `lcd_mode_status.json`。

## 目录

- `index.js`、`cordis.patch.yml`、`package.json`：DSH bundle（Host-only）。
- `helper/hid_protocol.py`：HydroShift LCD HID 协议（只实现 LCD 内容命令 + 只读握手）。
- `helper/lcd_helper.py`：状态驱动推流循环（15 fps，跨帧定时，异常自动停止）。
- `assets/states/`：正立的 480×480 状态动画 JPEG（974 帧）；`assets/states_ccw90/`：实机使用的预旋转副本。
- `tools/`：启动、停止、状态查看、恢复 L-Connect 服务，以及资产重建脚本 `build_assets.py` / `make_rotated_assets.py`。
- `deps/`：hidapi 0.16.0 Python 3.12 Windows x64 wheel 的 `hid.cp312-win_amd64.pyd`。
