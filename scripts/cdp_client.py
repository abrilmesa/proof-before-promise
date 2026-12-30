#!/usr/bin/env python3
"""A minimal Chrome DevTools Protocol client using only the standard library.

Used by scripts/dashboard_browser_check.py to inspect the dashboard the way a
person would: true device widths (headless Chrome's window cannot go below
500 px, but device-metrics emulation can), real Tab key presses, emulated
prefers-reduced-motion and print media, and JavaScript disabled.

The WebSocket framing is kept in small pure functions so it can be unit-tested
without a browser (tests/test_cdp_client.py).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from typing import Any

CHROME_CANDIDATES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium", "chromium-browser")
KEY_CODES = {"Tab": 9, "Enter": 13}


def find_chrome(explicit: str | None = None) -> str | None:
    for candidate in ([explicit] if explicit else []) + list(CHROME_CANDIDATES):
        if candidate and (os.path.exists(candidate) or shutil.which(candidate)):
            return candidate
    return None


def encode_frame(text: str, mask: bytes) -> bytes:
    """Encode one masked, final WebSocket text frame (client-to-server frames must be masked)."""
    data = text.encode("utf-8")
    length = len(data)
    if length < 126:
        header = bytes([0x81, 0x80 | length])
    elif length < 65536:
        header = bytes([0x81, 0x80 | 126]) + struct.pack(">H", length)
    else:
        header = bytes([0x81, 0x80 | 127]) + struct.pack(">Q", length)
    return header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def frame_payload_length(second_byte: int, extended: bytes) -> int:
    """Payload length from the second header byte and its 0, 2, or 8 extended bytes."""
    length = second_byte & 0x7F
    if length == 126:
        return struct.unpack(">H", extended)[0]
    if length == 127:
        return struct.unpack(">Q", extended)[0]
    return length


def extended_length_size(second_byte: int) -> int:
    return {126: 2, 127: 8}.get(second_byte & 0x7F, 0)


class DevTools:
    """One headless Chrome page driven over the DevTools Protocol."""

    def __init__(self, chrome: str, port: int = 9333) -> None:
        self.profile = tempfile.mkdtemp(prefix="pbp-cdp-")
        self.process = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}",
                                         f"--user-data-dir={self.profile}", "--no-first-run", "about:blank"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page = self._wait_for_page(port)
        host, path = page["webSocketDebuggerUrl"][len("ws://"):].split("/", 1)
        name, number = host.rsplit(":", 1)
        self.sock = socket.create_connection((name, int(number)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        response = b""
        while b"\r\n\r\n" not in response:
            response += self.sock.recv(4096)
        if b" 101 " not in response.split(b"\r\n", 1)[0]:
            raise ConnectionError("DevTools WebSocket handshake failed")
        self.next_id = 0

    @staticmethod
    def _wait_for_page(port: int) -> dict[str, Any]:
        for _ in range(150):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1))
                return next(t for t in targets if t["type"] == "page")
            except Exception:
                time.sleep(0.1)
        raise TimeoutError("Chrome did not expose a DevTools page")

    def _read(self, count: int) -> bytes:
        data = b""
        while len(data) < count:
            chunk = self.sock.recv(count - len(data))
            if not chunk:
                raise ConnectionError("DevTools connection closed")
            data += chunk
        return data

    def _receive(self) -> dict[str, Any]:
        message = b""
        while True:
            first, second = self._read(2)
            length = frame_payload_length(second, self._read(extended_length_size(second)))
            message += self._read(length)
            if first & 0x80:
                return json.loads(message)

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.next_id += 1
        self.sock.sendall(encode_frame(json.dumps({"id": self.next_id, "method": method, "params": params}), os.urandom(4)))
        while True:
            message = self._receive()
            if message.get("id") == self.next_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    def evaluate(self, expression: str) -> Any:
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        return result.get("result", {}).get("value")

    def open(self, url: str, width: int, height: int, mobile: bool = False, wait_for_ready: bool = True) -> bool:
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=mobile)
        self.call("Page.navigate", url=url)
        if not wait_for_ready:
            time.sleep(1.5)
            return True
        deadline = time.time() + 20
        time.sleep(0.2)
        while time.time() < deadline:
            if self.evaluate("document.body && document.body.dataset.ready === 'true'"):
                return True
            time.sleep(0.1)
        return False

    def press(self, key: str) -> None:
        for kind in ("rawKeyDown", "keyUp"):
            self.call("Input.dispatchKeyEvent", type=kind, key=key, code=key, windowsVirtualKeyCode=KEY_CODES[key])

    def visible_text(self) -> str:
        """Text that is actually laid out on the page (hidden elements excluded).

        Read from the DOM snapshot's layout tree rather than the DOM, so it works with
        JavaScript disabled and ignores text inside display:none elements.
        """
        snapshot = self.call("DOMSnapshot.captureSnapshot", computedStyles=[])
        strings = snapshot["strings"]
        rendered = snapshot["documents"][0]["layout"]["text"]
        return " ".join(" ".join(strings[i].split()) for i in rendered if i >= 0 and strings[i].strip())

    def screenshot(self, path: str) -> None:
        data = self.call("Page.captureScreenshot", format="png")["data"]
        with open(path, "wb") as handle:
            handle.write(base64.b64decode(data))

    def close(self) -> None:
        try:
            self.sock.close()
        finally:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
            shutil.rmtree(self.profile, ignore_errors=True)
