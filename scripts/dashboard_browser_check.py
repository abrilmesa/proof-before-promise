#!/usr/bin/env python3
"""Render the dashboard in a real browser (headless Chrome) and check nothing was lost or reworded.

    python3 scripts/dashboard_browser_check.py [--screenshots DIR] [--chrome PATH]

Starts the app on a free local port, loads it in headless Chrome, and compares
the rendered DOM text with /api/report: every claim, evidence ID and quote,
missing-evidence entry, policy control, condition, rule, stop condition,
fingerprint, limitation, and the verdict must appear verbatim. It also checks
the first-screen essentials and the recorded run panel.

It then drives the page over the DevTools Protocol (scripts/cdp_client.py) to
check behaviour a person would notice:
- no horizontal overflow and every section link visible at true device widths
  of 320, 390, 768 and 1440 CSS px (device-metrics emulation, not window size);
- the Tab order starts with the skip link, every focused element shows an
  outline, and the skip link moves focus to <main>;
- prefers-reduced-motion turns off smooth scrolling and transitions;
- with JavaScript disabled, the page explains why and shows no recommendation;
- in print media, the four status facts sit in two columns and fit on page one.

With --screenshots, it saves desktop (1440x900) and true phone-width (390x844)
first-screen PNGs for human inspection. This is a manual check (it needs
Chrome); the static accessibility and structure tests are in tests/test_web_ux.py.
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from app import create_server  # noqa: E402
from cdp_client import DevTools  # noqa: E402

CHROME_CANDIDATES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium", "chromium-browser")
# Headless Chrome will not make a window narrower than 500 px, so text checks run at 1440 and 500,
# behaviour at true phone widths is checked over the DevTools Protocol instead (see behaviour_checks).
VIEWPORTS = {"desktop": (1440, 900), "narrow": (500, 900)}


class TextCollector(HTMLParser):
    """Collect visible text and element ids from rendered HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.ids: set[str] = set()
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template", "noscript"):
            self._skip += 1
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        return " ".join(" ".join(self.parts).split())


def find_chrome(explicit: str | None) -> str | None:
    for candidate in ([explicit] if explicit else []) + list(CHROME_CANDIDATES):
        if candidate and (Path(candidate).exists() or shutil.which(candidate)):
            return candidate
    return None


def chrome(binary: str, profile: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([binary, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                           f"--user-data-dir={profile}", "--hide-scrollbars", "--virtual-time-budget=15000", *args],
                          capture_output=True, text=True, timeout=120)


def expected_strings(report: dict, run: dict) -> dict[str, list[str]]:
    """Everything that must appear verbatim, grouped for reporting."""
    d = report["decision"]
    groups = {
        "first screen": [d["recommendation"], d["pilot_status"], d["production_status"], d["permitted_scope"],
                         d["prohibited_scope"], report["executive_summary"]["headline"], report["meta"]["case_id"],
                         report["meta"]["vendor"]],
        "claims": [c["claim"] for c in report["claims"]] + [c["rationale"] for c in report["claims"]]
                  + [c["claim_source"]["source"] for c in report["claims"]],
        "evidence IDs and quotes": [e["evidence_id"] for c in report["claims"] for e in c["evidence"]]
                                   + [e["quote"] for c in report["claims"] for e in c["evidence"]],
        "missing evidence": [m["id"] for m in report["missing_evidence"]] + [m["why_it_matters"] for m in report["missing_evidence"]]
                            + [m["requested_evidence"] for m in report["missing_evidence"]],
        "policy controls": [p["requirement"]["quote"] for p in report["policy_controls"]] + [p["rationale"] for p in report["policy_controls"]]
                           + [f["quote"] for p in report["policy_controls"] for f in p["findings"]],
        "conditions": [c["condition"] for c in d["conditions"]] + [c["acceptance_criterion"] for c in d["conditions"]]
                      + [c["owner"] for c in d["conditions"]],
        "rules and stops": [r["rule"] for r in d["rules"]] + [r["outcome"] for r in d["rules_applied"]] + d["stop_conditions"]
                           + [d["policy_basis"]["quote"]],
        "perspectives": [p["position"] for p in report["perspectives"].values()] + [p["argument"] for p in report["perspectives"].values()],
        "integrity": [report["integrity"]["evidence_sha256"], report["integrity"]["ledger_sha256"], report["integrity"]["rule"]],
        "limitations, method, questions": report["limitations"] + report["methodology"] + report["vendor_questions"],
    }
    if run.get("available"):
        groups["recorded run"] = [run["run_id"], run["record"]["status"]] + [s["purpose"] for s in run["record"]["steps"]]
    return groups


TRUE_WIDTHS = (320, 390, 768, 1440)
A4_CONTENT_HEIGHT_PX = 1000  # A4 is about 1123 CSS px tall; leave room for the default print margins.
LAYOUT_PROBE = """(() => { const W = document.documentElement.clientWidth;
  const links = [...document.querySelectorAll('.section-nav a')];
  return {scrollWidth: document.documentElement.scrollWidth, width: W,
          hiddenLinks: links.filter(a => { const r = a.getBoundingClientRect(); return r.left < 0 || r.right > W; }).map(a => a.textContent)}; })()"""
FOCUS_PROBE = """(() => { const e = document.activeElement; const s = getComputedStyle(e);
  return {tag: e.tagName.toLowerCase(), id: e.id, text: (e.textContent || '').trim().slice(0, 40),
          outline: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2}; })()"""


def behaviour_checks(binary: str, url: str, shots: Path | None) -> tuple[list[str], list[str]]:
    """Return (observations, failures) from driving the page over the DevTools Protocol."""
    notes, failures = [], []
    browser = DevTools(binary)
    try:
        for width in TRUE_WIDTHS:
            if not browser.open(url, width, 844, mobile=width < 768):
                failures.append(f"{width}px: page did not finish rendering")
                continue
            layout = browser.evaluate(LAYOUT_PROBE)
            notes.append(f"{width}px: page width {layout['scrollWidth']}/{layout['width']}, hidden section links {len(layout['hiddenLinks'])}")
            if layout["scrollWidth"] > layout["width"]:
                failures.append(f"{width}px: horizontal overflow ({layout['scrollWidth']} > {layout['width']})")
            if layout["hiddenLinks"]:
                failures.append(f"{width}px: section links off-screen: {layout['hiddenLinks']}")
            if shots and width in (390, 1440):
                browser.screenshot(str(shots / f"{'phone' if width == 390 else 'desktop'}-first-screen.png"))

        browser.open(url, 1440, 900)
        order = []
        for _ in range(12):
            browser.press("Tab")
            order.append(browser.evaluate(FOCUS_PROBE))
        notes.append("Tab order: " + " > ".join(f.get("text") or f.get("tag") for f in order))
        if order[0].get("text") != "Skip to the decision":
            failures.append(f"first Tab stop is not the skip link: {order[0]}")
        failures += [f"focused element has no visible outline: {f}" for f in order if not f["outline"]]
        browser.open(url, 1440, 900)
        browser.press("Tab")
        browser.press("Enter")
        target = browser.evaluate("document.activeElement.id")
        notes.append(f"skip link moves focus to #{target}")
        if target != "main":
            failures.append(f"skip link moved focus to {target!r}, not main")

        browser.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
        browser.open(url, 1440, 900)
        motion = browser.evaluate("[getComputedStyle(document.documentElement).scrollBehavior, "
                                  "getComputedStyle(document.querySelector('.button')).transitionDuration]")
        notes.append(f"reduced motion: scroll-behavior {motion[0]}, button transition {motion[1]}")
        if motion != ["auto", "0s"]:
            failures.append(f"prefers-reduced-motion not honoured: {motion}")
        browser.call("Emulation.setEmulatedMedia", media="print", features=[])
        printed = browser.evaluate("""(() => { const panel = document.querySelector('.status-panel').getBoundingClientRect();
          return {columns: getComputedStyle(document.querySelector('.status-list')).gridTemplateColumns.split(' ').length,
                  bottom: Math.round(panel.bottom + scrollY), topbar: getComputedStyle(document.querySelector('.topbar')).display}; })()""")
        notes.append(f"print: status facts in {printed['columns']} columns, panel ends at {printed['bottom']}px, header {printed['topbar']}")
        if printed["columns"] != 2 or printed["bottom"] > A4_CONTENT_HEIGHT_PX or printed["topbar"] != "none":
            failures.append(f"print layout: {printed}")
        browser.call("Emulation.setEmulatedMedia", media="", features=[])

        browser.call("Emulation.setScriptExecutionDisabled", value=True)
        browser.open(url, 1440, 900, wait_for_ready=False)
        text = browser.visible_text()
        notes.append("no JavaScript: " + ("explains itself" if "needs JavaScript to show the assessment" in text else "NO explanation"))
        if "needs JavaScript to show the assessment" not in text:
            failures.append("with JavaScript disabled the page does not explain why nothing is shown")
        if "Loading the assessment" in text:
            failures.append("with JavaScript disabled the page claims to be loading")
    finally:
        browser.close()
    return notes, failures


def main(argv: list[str]) -> int:
    shots = Path(argv[argv.index("--screenshots") + 1]).resolve() if "--screenshots" in argv else None
    binary = find_chrome(argv[argv.index("--chrome") + 1] if "--chrome" in argv else None)
    if not binary:
        print("BLOCKED — Chrome or Chromium was not found")
        return 2
    server = create_server(port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        report = json.load(urlopen(url + "api/report", timeout=10))
        run = json.load(urlopen(url + "api/run", timeout=10))
        failures, counts = [], {}
        with tempfile.TemporaryDirectory(prefix="pbp-chrome-") as temp:
            profile = Path(temp)
            for name, (width, height) in VIEWPORTS.items():
                dom = chrome(binary, profile, f"--window-size={width},{height}", "--dump-dom", url).stdout
                collector = TextCollector()
                collector.feed(dom)
                text = collector.text()
                if 'data-ready="true"' not in dom:
                    failures.append(f"{name}: page did not finish rendering (no data-ready)")
                for group, strings in expected_strings(report, run).items():
                    missing = [s for s in strings if " ".join(html.unescape(str(s)).split()) not in text]
                    counts[f"{name}: {group}"] = f"{len(strings) - len(missing)}/{len(strings)}"
                    failures += [f"{name}: {group}: not rendered verbatim: {s[:90]!r}" for s in missing]
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
        notes, behaviour_failures = behaviour_checks(binary, url, shots)
        failures += behaviour_failures
    finally:
        server.shutdown()
        server.server_close()
    for key, value in counts.items():
        print(f"  {value:>7}  {key}")
    for note in notes:
        print(f"  · {note}")
    if failures:
        print(f"FAIL — {len(failures)} problem(s):")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("PASS — every checked value is rendered verbatim at 1440 px and 500 px (headless Chrome's minimum "
          "window width), and layout, keyboard, motion, print, and no-JavaScript behaviour checks pass")
    if shots:
        print(f"Screenshots: {shots}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
