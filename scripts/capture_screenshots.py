#!/usr/bin/env python3
"""Capture the submission screenshots from the real, running dashboard.

    python3 scripts/capture_screenshots.py [--out submission/screenshots]

Starts the app on a free local port and drives headless Chrome over the DevTools
Protocol (scripts/cdp_client.py). Every image is the live page as served from the
current engine, evidence, ledger, and recorded run; nothing is mocked or edited.
Reduced motion is emulated so scrolling is instant. Needs Chrome.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from app import create_server  # noqa: E402
from cdp_client import DevTools, find_chrome  # noqa: E402

DESKTOP = (1440, 900)
PHONE = (390, 844)
HEADER_CLEARANCE = 132  # the sticky desktop header

# (file name, URL fragment to load, element to scroll to or None, viewport, mobile)
SHOTS = (
    ("01-decision-first-screen.png", "", None, DESKTOP, False),
    ("02-next-actions-pilot-gates.png", "", "next", DESKTOP, False),
    ("03-claim-C-04-evidence-trail.png", "#claim-C-04", "claim-C-04", DESKTOP, False),
    ("04-decision-rules-and-stop-conditions.png", "", "decision-rules", DESKTOP, False),
    ("05-recorded-agent-run.png", "", "run-panel", DESKTOP, False),
    ("06-integrity-and-fingerprints.png", "", "integrity", DESKTOP, False),
    ("07-phone-first-screen.png", "", None, PHONE, True),
)


def capture(out: Path, chrome: str) -> list[Path]:
    server = create_server(port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    browser = DevTools(chrome, port=9343)
    written = []
    try:
        browser.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
        browser.call("Emulation.setScrollbarsHidden", hidden=True)
        for name, fragment, target, (width, height), mobile in SHOTS:
            if not browser.open(base + fragment, width, height, mobile=mobile):
                raise RuntimeError(f"{name}: the dashboard did not finish rendering")
            if target:
                found = browser.evaluate(
                    f"(() => {{ const found = document.getElementById({target!r}); if (!found) return false;"
                    " const e = found.closest('.panel, .phase-grid') || found;"  # show the whole panel, heading included
                    f" window.scrollTo(0, e.getBoundingClientRect().top + scrollY - {HEADER_CLEARANCE if not mobile else 16});"
                    " return true; })()")
                if not found:
                    raise RuntimeError(f"{name}: element #{target} not found")
            path = out / name
            browser.screenshot(str(path))
            written.append(path)
    finally:
        browser.close()
        server.shutdown()
        server.server_close()
    return written


def main(argv: list[str]) -> int:
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else PROJECT_ROOT / "submission" / "screenshots"
    chrome = find_chrome()
    if not chrome:
        print("BLOCKED — Chrome or Chromium was not found")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    for path in capture(out, chrome):
        print(f"wrote {path.relative_to(PROJECT_ROOT) if path.is_relative_to(PROJECT_ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
