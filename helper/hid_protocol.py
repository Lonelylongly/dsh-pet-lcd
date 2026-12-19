"""HydroShift LCD (1st gen) HID protocol for Windows — LCD content only.

Ported from the open-source lian-li-linux project (MIT), specifically
crates/lianli-devices/src/hydroshift_lcd/{protocol.rs,controller.rs}.
Only the LCD-related commands are implemented here. No fan / pump / RGB
writes are ever sent by this module.

USB identity (from the upstream Linux driver):
    VID 0x0416, PID 0x7398 (HydroShift LCD), 0x7399 (RGB), 0x739A (TL)
    interface 1, vendor HID usage page 0xFF1A

Report layout:
    Report ID 1, 64 bytes    A command  (firmware query / handshake / PWM)
    Report ID 2, 1024 bytes  B command  (LCD control, chunked JPEG/H.264)
    Report ID 3, 512 bytes   C command  (chunked frames, fw >= 1.2)

We deliberately never call the A-command setters (0x8A/0x8B/0x83...).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Optional

# The pure-python hidapi binding lives in the plugin's deps/ directory.
_DEPS = Path(__file__).resolve().parent.parent / "deps"
if _DEPS.is_dir() and str(_DEPS) not in sys.path:
    sys.path.insert(0, str(_DEPS))

import hid  # noqa: E402

VID = 0x0416
# PID 0x7398 is the original HydroShift LCD. The RGB/TL and Galahad siblings
# share the protocol; keep the list explicit so we never grab an unrelated HID.
SUPPORTED_PIDS = (0x7398, 0x7399, 0x739A, 0x7391, 0x7395)
DEFAULT_PID = 0x7398

REPORT_A = 0x01
REPORT_B = 0x02
REPORT_C = 0x03

A_PACKET_SIZE = 64
B_PACKET_SIZE = 1024
C_PACKET_SIZE = 512
HEADER_LEN = 11
A_HEADER_LEN = 6
B_MAX_PAYLOAD = B_PACKET_SIZE - HEADER_LEN   # 1013
C_MAX_PAYLOAD = C_PACKET_SIZE - HEADER_LEN   # 501

# A commands — only the read-only probes are used here.
CMD_HANDSHAKE = 0x81
CMD_GET_FIRMWARE = 0x86
# B/C commands used for LCD content.
CMD_LCD_CONTROL = 0x0C
CMD_SEND_H264 = 0x0D
CMD_SEND_JPEG = 0x0E
CMD_LCD_AVAILABLE = 0x17

# LcdControlMode values from upstream mod.rs
LCD_MODE_APPLICATION = 1
LCD_MODE_SETTING = 4


class LCDError(RuntimeError):
    pass


def enumerate_devices():
    """Return candidate HID interfaces (only vendor-page, interface 1 by default)."""
    found = []
    for pid in SUPPORTED_PIDS:
        try:
            infos = hid.enumerate(VID, pid)
        except Exception:
            continue
        for info in infos:
            found.append(info)
    return found


def pick_device(pid: int = DEFAULT_PID, serial: Optional[str] = None):
    infos = hid.enumerate(VID, pid)
    cands = [i for i in infos if i.get("interface_number") == 1]
    if not cands:
        # Some hidapi builds omit interface_number on Windows; fall back to all.
        cands = infos
    if serial:
        cands = [i for i in cands if (i.get("serial_number") or "").lower() == serial.lower()]
    return cands[0] if cands else None


def _a_packet(cmd: int, payload: bytes = b"") -> bytes:
    if len(payload) > A_PACKET_SIZE - A_HEADER_LEN:
        raise ValueError("A payload too large")
    pkt = bytearray(A_PACKET_SIZE)
    pkt[0] = REPORT_A
    pkt[1] = cmd
    pkt[5] = len(payload)
    pkt[A_HEADER_LEN:A_HEADER_LEN + len(payload)] = payload
    return bytes(pkt)


def _chunk_packet(report_id: int, pkt_size: int, cmd: int, total: int,
                  index: int, payload: bytes) -> bytes:
    pkt = bytearray(pkt_size)
    pkt[0] = report_id
    pkt[1] = cmd
    pkt[2:6] = total.to_bytes(4, "big")
    pkt[6:9] = index.to_bytes(3, "big")
    pkt[9:11] = len(payload).to_bytes(2, "big")
    pkt[HEADER_LEN:HEADER_LEN + len(payload)] = payload
    return bytes(pkt)


def parse_firmware_version(fw: str):
    """Mirror upstream parse_firmware_version: take the last numeric major.minor."""
    import re
    nums = re.findall(r"(\d+)\.(\d+)", fw)
    if nums:
        major, minor = nums[-1]
        return int(major), int(minor)
    return None


class HydroShiftLCD:
    """Small Windows port of the upstream LCD controller (content commands only)."""

    def __init__(self, pid: int = DEFAULT_PID, serial: Optional[str] = None,
                 debug: bool = False):
        self.pid = pid
        self.debug = debug
        info = pick_device(pid, serial)
        if info is None:
            raise LCDError(
                f"未找到 HydroShift LCD（VID {VID:#06x} / PID {pid:#06x}）的 HID 接口；"
                "请确认水冷屏的 USB 数据线已接好，且没有其它程序独占设备。"
            )
        self.info = info
        self.path = info["path"]
        self.product = info.get("product_string") or ""
        self.serial = info.get("serial_number") or ""
        self.dev = hid.device()
        self.dev.open_path(self.path)
        try:
            self.dev.set_nonblocking(0)
        except Exception:
            pass
        self.firmware = ""
        self.version: Optional[tuple[int, int]] = None
        self.use_c = True

    # ---------- low-level ----------
    def _log(self, *a):
        if self.debug:
            print("[hid]", *a, flush=True)

    def read(self, size: int = 512, timeout_ms: int = 300):
        try:
            return bytes(self.dev.read(size, timeout_ms))
        except Exception as e:
            raise LCDError(f"HID 读取失败: {e}") from e

    def write(self, pkt: bytes):
        try:
            n = self.dev.write(pkt)
        except Exception as e:
            raise LCDError(f"HID 写入失败: {e}") from e
        if n is None or n < 0:
            raise LCDError("HID 写入失败（hidapi 返回负数）")
        return n

    def _drain(self, tries: int = 6, timeout_ms: int = 15):
        for _ in range(tries):
            got = self.read(512, timeout_ms)
            if not got:
                break

    def _read_a_response(self, cmd: int, timeout_ms: int = 2000):
        deadline = time.time() + timeout_ms / 1000.0
        while time.time() < deadline:
            buf = self.read(64, 200)
            if not buf:
                continue
            if len(buf) > 1 and buf[1] == cmd:
                return buf
            self._log("discard", buf[:16].hex())
        return None

    # ---------- read-only probes ----------
    def query_firmware(self, timeout_ms: int = 3000) -> str:
        self._drain()
        self.write(_a_packet(CMD_GET_FIRMWARE))
        buf = self._read_a_response(CMD_GET_FIRMWARE, timeout_ms)
        if not buf:
            raise LCDError("固件查询超时（没有收到 0x86 响应）")
        data_len = buf[5] if len(buf) > 5 else 0
        data = bytes(buf[A_HEADER_LEN:A_HEADER_LEN + data_len])
        self.firmware = data.decode("utf-8", "replace").rstrip("\x00")
        self.version = parse_firmware_version(self.firmware)
        # The second response is a date/time string; consume it to keep the queue clean.
        try:
            self.read(64, 400)
        except LCDError:
            pass
        # C commands (512-byte packets) exist on firmware >= 1.2 for this variant.
        self.use_c = bool(self.version and self.version >= (1, 2))
        return self.firmware

    def handshake(self) -> dict:
        """Read-only telemetry query (fan/pump RPM + coolant temperature)."""
        self._drain()
        self.write(_a_packet(CMD_HANDSHAKE))
        buf = self._read_a_response(CMD_HANDSHAKE, 2000)
        if not buf:
            raise LCDError("握手超时（没有收到 0x81 响应）")
        dl = buf[5]
        data = bytes(buf[A_HEADER_LEN:A_HEADER_LEN + dl])
        out = {"fan_rpm": None, "pump_rpm": None, "temp_valid": False, "coolant_c": None}
        if dl >= 4:
            out["fan_rpm"] = (data[0] << 8) | data[1]
            out["pump_rpm"] = (data[2] << 8) | data[3]
        if dl >= 5:
            out["temp_valid"] = data[4] != 0
        if dl >= 7:
            out["coolant_c"] = data[5] + (data[6] % 10) / 10.0
        return out

    # ---------- LCD content commands ----------
    def send_lcd_control(self, mode: int = LCD_MODE_APPLICATION, brightness: int = 50,
                         rotation: int = 0):
        """Ask the screen to show content from the application (not its local UI)."""
        payload = bytes([mode, max(0, min(100, brightness)), rotation & 3, 0, 0, 0, 0, 24])
        self._send_b_command(CMD_LCD_CONTROL, payload)

    def _ack(self, timeout_ms: int = 20):
        try:
            return self.read(512, timeout_ms)
        except LCDError:
            return b""

    def _send_b_command(self, cmd: int, payload: bytes):
        total = len(payload)
        off = 0
        idx = 0
        while True:
            chunk = payload[off:off + B_MAX_PAYLOAD]
            pkt = _chunk_packet(REPORT_B, B_PACKET_SIZE, cmd, total, idx, chunk)
            self.write(pkt)
            off += len(chunk)
            idx += 1
            if off >= total:
                break
        self._ack(30)

    def send_jpeg(self, jpeg: bytes, force_b: bool = False) -> dict:
        """Send one complete JPEG. Returns timing info."""
        t0 = time.perf_counter()
        if force_b or not self.use_c:
            report_id, pkt_size, max_payload = REPORT_B, B_PACKET_SIZE, B_MAX_PAYLOAD
        else:
            report_id, pkt_size, max_payload = REPORT_C, C_PACKET_SIZE, C_MAX_PAYLOAD
        total = len(jpeg)
        off = 0
        idx = 0
        writes = 0
        while True:
            chunk = jpeg[off:off + max_payload]
            pkt = _chunk_packet(report_id, pkt_size, CMD_SEND_JPEG, total, idx, chunk)
            self.write(pkt)
            writes += 1
            off += len(chunk)
            idx += 1
            if off >= total:
                break
        ack = self._ack(20)
        dt = time.perf_counter() - t0
        return {"seconds": dt, "packets": writes, "bytes": total, "ack_bytes": len(ack),
                "report": report_id}

    def lcd_available(self) -> Optional[bool]:
        """B-command 0x17 (from upstream check_and_recover_lcd)."""
        pkt = bytearray(B_PACKET_SIZE)
        pkt[0] = REPORT_B
        pkt[1] = CMD_LCD_AVAILABLE
        self.write(bytes(pkt))
        deadline = time.time() + 1.0
        while time.time() < deadline:
            buf = self.read(512, 200)
            if not buf:
                continue
            if len(buf) > 1 and buf[1] == CMD_LCD_AVAILABLE:
                # upstream: data_len = (buf[9] << 8) | buf[10]; true when len==1 && buf[11]==0
                if len(buf) >= 12:
                    return ((buf[9] << 8) | buf[10]) == 1 and buf[11] == 0
                return False
        return None

    def close(self):
        try:
            self.dev.close()
        except Exception:
            pass
