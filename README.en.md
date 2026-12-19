# dsh-pet-lcd

Mirror the DSH desktop pet's work state onto a **Lian Li HydroShift (1st gen) 480×480 LCD** in real time.

Chinese documentation: [README.md](README.md).

![Seven 480x480 work-state frames](docs/preview_states.png)

## How it works

- **DSH host plugin (`index.js`)** listens to `session/event` and mirrors the same six work states as dsh-pet (`thinking`, `working`, `result`, `waiting`, `success`, `error`) into `%USERPROFILE%\.dsh\dsh-pet-lcd\state.json`. It never touches HID.
- **Elevated streamer (`helper/lcd_helper.py`)** reads that state file and sends the matching 480×480 animation at 15 fps over USB HID (1024-byte B reports, JPEG frames).
- **Launcher (`tools/lcd_mode.ps1`)** briefly stops `LConnectServiceWatcher` / `LConnectService` — otherwise L-Connect keeps streaming its old GIF and fights our frames — and restores them in a `finally` block. It never sends fan, pump or RGB commands.
- A single-instance guard in both the GUI and the launcher prevents two streamers from fighting over the screen.

## Requirements

- Windows 10/11 x64
- DSH Desktop with the Python runtime (provides `%USERPROFILE%\.dsh\dsh-runtimes\...\python.exe`)
- Lian Li L-Connect 3 installed and the HydroShift LCD 1st-gen connected (tested: VID `0x0416`, PID `0x7398`, firmware 1.3 = string `V3.0C.013`)
- `dsh-pet` optional but recommended; the state bridge works without it (it listens to DSH session events directly)

Only this configuration has been tested on real hardware. Sister PIDs in the protocol list (0x7399 / 0x739A / 0x7391 / 0x7395) are untested.

## Quick start — GUI (recommended)

Double-click `桌宠水冷屏.exe` in the workspace root (same binary as `tools/DSH-Pet-LCD.exe`), and accept the UAC prompt. The window shows the live streamer status and the current pet state.

1. Click **开启水冷屏** (start) → **运行中 · 实时同步**
2. Click **关闭并恢复 L-Connect** (stop) when done
3. Bottom checkbox **最小化时收起到系统托盘** (default on): minimizing hides the window in the notification area and keeps streaming. **Single-click or double-click** the tray icon to restore (and double-clicking the desktop shortcut also wakes the hidden window); right-click for open/start/stop/exit.
4. Bottom checkbox **开机自启动（登录后启动并收起到托盘）**: creates a logon-triggered Windows scheduled task `DSH-Pet-LCD-AutoStart` that launches the controller elevated at sign-in, hidden to the tray (no UAC prompt). It does **not** auto-start streaming; use the tray menu. Unchecking deletes the task.
5. Closing the window (X) asks for confirmation, then stops streaming and restores L-Connect.
6. A desktop shortcut named **桌宠水冷屏** is created for convenience.

## CLI fallback

- `tools\lcd_on.cmd` → UAC → runs `lcd_mode.ps1` in the background
- `tools\lcd_stop.cmd` → writes the stop flag; the wrapper then restores L-Connect
- `tools\lcd_status.cmd` → show status / last log lines
- `tools\restore_lconnect.cmd` → emergency recovery: start `LConnectServiceWatcher` and `LConnectService`

`powershell -ExecutionPolicy Bypass -File tools\lcd_mode.ps1 -DurationSec 30` runs a timed session from an already-elevated PowerShell.

## State mapping

| State | Trigger | Animation |
|---|---|---|
| idle | no active turn / terminal state window ended | 待机呼吸休闲 |
| thinking | turn/start | 工作状态-思考冒泡 |
| working | tool/call | 工作状态-忙碌点按 |
| result | tool/result | 工作状态-清点归档 |
| waiting | approval/asked, ask_user_question | 工作状态-原地踱步张望 |
| success | turn/end completed (shown 6 s) | 工作状态-雀跃庆祝 |
| error | turn/end error / max-tokens / timeout (shown 8 s) | 工作状态-垂头叹气冒汗 |

`successHoldMs` / `errorHoldMs` can be tuned in the `config:` block of `cordis.patch.yml`.

## Safety and limitations

- **While streaming, L-Connect services are paused.** Fan/pump curves and monitoring from L-Connect are inactive; the cooler falls back to its hardware default policy. Do not leave it streaming unattended under heavy load. Press stop to restore L-Connect.
- The HID protocol comes from the MIT-licensed reverse-engineering project [lian-li-linux](https://github.com/emircal/lian-li-linux), not from an official Lian Li API. Firmware or model differences may break it.
- The panel content is pre-rotated 90° counter-clockwise in `assets/states_ccw90/` because on the tested machine sending `rotation=0` makes a raw frame appear rotated 90° clockwise. Other mounts may need `assets/states` and/or the rotation value adjusted in `lcd_mode.ps1` / `lcd_helper.py`.
- The state mapping is a simplified version of dsh-pet's work-status logic (no multi-session priority, goal continuation rounds, or automation-round suppression).
- Windows-only, x64, CPython 3.12 for the bundled hidapi extension.

## Packaging / publishing

- Runtime package: `npm pack` output includes `index.js`, `cordis.patch.yml`, `locale/`, `docs/`, `assets/`, `helper/`, `tools/`, `deps/`, `licenses/` and the readmes (about 105 MB unpacked).
- The plugin is a DSH **bundle** (`dsh.bundle.patch` → `cordis.patch.yml`) with localized display metadata (`locale/zh.json`, `locale/en.json`), an icon and a detail document.
- To list it in the DSH plugin market, publish the repository publicly, add the GitHub topic `dsh-plugin`, (optionally) publish the npm package, then submit one entry to the [awesome-dsh-plugin registry](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin) — dsh-market reads that catalog. See `docs/PUBLISHING.md`.

## Licenses

Own code: MIT (`LICENSE`). Portions derive from dsh-pet (MIT) and lian-li-linux (MIT); the bundled cython-hidapi wheel is redistributed under its BSD-style license. See `THIRD_PARTY_NOTICES.md` and `licenses/`.
