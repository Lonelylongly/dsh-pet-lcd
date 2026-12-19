#!/usr/bin/env python
"""dsh-pet-lcd streamer: mirror dsh-pet work-state animations to the HydroShift LCD.

MUST be run elevated on Windows because the L-Connect service has to be stopped
(by the wrapper script) for the duration of the stream.  This script itself
only speaks the LCD content protocol; it never sends fan / pump / RGB commands.

State input
-----------
A tiny JSON file written by the DSH companion plugin:
    {"state": "idle" | "thinking" | "working" | "result" | "waiting" | "success" | "error",
     "updatedAt": 1730000000000, "task": "..."}

Usage
-----
    python lcd_helper.py --state-file ...\\state.json --assets-dir ...\\assets\\states_ccw90
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from hid_protocol import HydroShiftLCD, LCDError  # noqa: E402

STATES = ("idle", "thinking", "working", "result", "waiting", "success", "error")
DEFAULT_STATE = "idle"


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def data_dir_for(state_file: Path) -> Path:
    return state_file.parent


def read_state(state_file: Path):
    """Return (state, stop_requested). Missing / malformed file -> idle."""
    try:
        obj = json.loads(state_file.read_text(encoding="utf-8-sig"))
        if not isinstance(obj, dict):
            return DEFAULT_STATE, False
        if obj.get("stop") is True:
            return DEFAULT_STATE, True
        st = str(obj.get("state") or DEFAULT_STATE)
        if st not in STATES:
            st = DEFAULT_STATE
        return st, False
    except FileNotFoundError:
        return DEFAULT_STATE, False
    except Exception:
        return DEFAULT_STATE, False


def load_assets(assets_dir: Path):
    cache = {}
    for st in STATES:
        d = assets_dir / st
        files = sorted(d.glob("*.jpg")) if d.is_dir() else []
        if not files:
            raise SystemExit(f"missing asset frames for state={st!r} in {d}")
        cache[st] = [p.read_bytes() for p in files]
        log(f"assets {st}: {len(cache[st])} frames")
    return cache


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-file", default=os.path.join(os.path.expanduser("~"), ".dsh", "dsh-pet-lcd", "state.json"))
    ap.add_argument("--assets-dir", default=str(PLUGIN_ROOT / "assets" / "states_ccw90"))
    ap.add_argument("--fps", type=float, default=15.0)
    ap.add_argument("--brightness", type=int, default=50)
    ap.add_argument("--max-seconds", type=float, default=0.0, help="0 = run until the stop flag is written")
    ap.add_argument("--success-hold", type=float, default=6.0)
    ap.add_argument("--error-hold", type=float, default=8.0)
    ap.add_argument("--pid", type=lambda s: int(s, 0), default=0x7398)
    ap.add_argument("--serial", default="")
    args = ap.parse_args()

    state_file = Path(args.state_file)
    data_dir = data_dir_for(state_file)
    data_dir.mkdir(parents=True, exist_ok=True)
    stop_flag = data_dir / "stop"
    # remove a stale stop flag from a previous session
    try:
        stop_flag.unlink()
    except FileNotFoundError:
        pass

    log("=== dsh-pet-lcd helper starting ===")
    log(f"state file: {state_file}")
    log(f"assets: {args.assets_dir}")

    # ---- assets ----
    cache = load_assets(Path(args.assets_dir))

    # ---- HID device ----
    try:
        lcd = HydroShiftLCD(pid=args.pid, serial=(args.serial or None))
    except Exception as e:
        log(f"FATAL: cannot open HydroShift LCD: {e}")
        return 3
    log(f"opened: {lcd.product} serial={lcd.serial} fw={lcd.firmware!r}")
    try:
        fw = lcd.query_firmware()
        log(f"firmware: {fw!r} (use_c={lcd.use_c})")
        try:
            log(f"handshake (read-only telemetry): {lcd.handshake()}")
        except Exception as e:
            log(f"handshake warning: {e}")
        # B-report path is what works reliably on Windows with our HIDAPI build.
        # rotation=0 turns off the hardware's own rotation; our asset directory is pre-rotated.
        lcd.send_lcd_control(mode=1, brightness=args.brightness, rotation=0)
        log(f"LCD control: Application mode, brightness={args.brightness}, rotation=0")
        time.sleep(0.15)
    except Exception as e:
        log(f"FATAL during LCD init: {e}")
        try: lcd.close()
        except Exception: pass
        return 4

    # ---- streaming loop ----
    cur_file_state = None
    cur_effective = None
    cur_since = 0.0
    eff = DEFAULT_STATE
    idx = 0
    frames_sent = 0
    errors = 0
    startup = time.monotonic()
    frame_interval = 1.0 / max(1.0, args.fps)
    next_deadline = time.monotonic()
    last_report = startup
    next_log_at = startup

    try:
        while True:
            now = time.monotonic()
            if args.max_seconds and now - startup >= args.max_seconds:
                log("max-seconds reached, stopping")
                break
            if stop_flag.exists():
                log("stop flag found, stopping")
                break

            st, want_stop = read_state(state_file)
            if want_stop:
                log("state file requests stop, stopping")
                break

            if st != cur_file_state:
                cur_file_state = st
                cur_since = now
                log(f"state -> {st}")
            # terminal states are transient: after their hold window fall back to idle
            eff = st
            if st == "success" and now - cur_since >= args.success_hold:
                eff = "idle"
            elif st == "error" and now - cur_since >= args.error_hold:
                eff = "idle"

            if eff != cur_effective:
                cur_effective = eff
                idx = 0
                log(f"display -> {eff}")

            frames = cache[eff]
            jpeg = frames[idx % len(frames)]
            try:
                res = lcd.send_jpeg(jpeg, force_b=True)
            except Exception as e:
                errors += 1
                log(f"send error #{errors}: {e}")
                if errors >= 3:
                    log("too many send errors, stopping")
                    break
                time.sleep(0.25)
                next_deadline = time.monotonic()
                continue
            errors = 0
            idx += 1
            frames_sent += 1

            now2 = time.monotonic()
            if now2 - last_report >= 5.0:
                log(f"alive: frames={frames_sent} state={st} eff={eff} fps_now~{frames_sent/(now2-startup):.1f}")
                last_report = now2

            next_deadline += frame_interval
            if next_deadline < now2 - 0.25:
                # we fell behind; skip ahead instead of accumulating delays
                next_deadline = now2 + frame_interval
            sleep_for = next_deadline - time.monotonic()
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        log("KeyboardInterrupt, stopping")
    except Exception as e:
        log(f"FATAL in stream loop: {type(e).__name__}: {e}")
        return 5
    finally:
        try:
            lcd.close()
        except Exception:
            pass
        log(f"=== helper stopped: frames={frames_sent} ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
