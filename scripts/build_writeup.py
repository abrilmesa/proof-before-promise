#!/usr/bin/env python3
"""Build the competition write-up PDF from its editable HTML source.

    python3 scripts/build_writeup.py [--preview DIR]

The source is submission/writeup/ProofBeforePromise_Writeup.html. Every
{{placeholder}} in it is filled from the live project — the engine report, the
verified decision-room run, and the test suite — so the PDF cannot state a
number the project does not produce. The PDF is printed by headless Chrome
(scripts/cdp_client.py) to submission/ProofBeforePromise_Writeup.pdf.

--preview DIR also renders every PDF page to PNG with macOS PDFKit (via swift)
for visual inspection. Needs Chrome; --preview needs macOS.
"""

from __future__ import annotations

import base64
import html
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from engine import build_report  # noqa: E402

SOURCE = PROJECT_ROOT / "submission" / "writeup" / "ProofBeforePromise_Writeup.html"
OUTPUT = PROJECT_ROOT / "submission" / "ProofBeforePromise_Writeup.pdf"
DECISION_RUN = PROJECT_ROOT / "runs" / "2026-11-13-PBP-2026-001-decision-room"
PAGE_RANGE = (2, 3)

RENDER_PAGES_SWIFT = r"""
import Foundation
import PDFKit
import AppKit
let args = CommandLine.arguments
let doc = PDFDocument(url: URL(fileURLWithPath: args[1]))!
for i in 0..<doc.pageCount {
    let page = doc.page(at: i)!
    let box = page.bounds(for: .mediaBox)
    let scale: CGFloat = 1.6
    let image = page.thumbnail(of: NSSize(width: box.width * scale, height: box.height * scale), for: .mediaBox)
    let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(args[2])/page-\(i + 1).png"))
}
print(doc.pageCount)
"""


def test_count() -> int:
    return unittest.defaultTestLoader.discover(str(PROJECT_ROOT / "tests"), top_level_dir=str(PROJECT_ROOT / "tests")).countTestCases()


def values() -> dict[str, str]:
    """Every placeholder value, read from the live project."""
    import run_record
    from verify_citations import report_citations

    report = build_report()
    decision, metrics, integrity = report["decision"], report["metrics"], report["integrity"]
    run = run_record.verify_run(DECISION_RUN)
    if run["result"] != "PASS":
        raise SystemExit(f"the decision-room run does not verify: {run['failures']}")
    controls = Counter(control["outcome"] for control in report["policy_controls"])
    return {
        "claims": str(metrics["claims"]),
        "evidence_items": str(len(report["evidence_register"])),
        "missing": str(metrics["missing_evidence"]),
        "recommendation": decision["recommendation"],
        "pilot_status": decision["pilot_status"],
        "production_status": decision["production_status"],
        "permitted_scope": decision["permitted_scope"],
        "status_counts": ", ".join(f"{n} {status}" for status, n in metrics["status_counts"].items()),
        "fully_substantiated": str(metrics["fully_substantiated_pct"]),
        "control_counts": ", ".join(f"{n} {outcome}" for outcome, n in sorted(controls.items(), key=lambda kv: -kv[1])),
        "controls": str(len(report["policy_controls"])),
        "integrity_status": integrity["status"],
        "citations_verified": str(integrity["citations_verified"]),
        "citations_checked": str(integrity["citations_checked"]),
        # The same count verify_citations.py prints ("all N citations are verbatim").
        "report_quotations": str(len(report_citations(report))),
        "run_quotes_verified": str(run["line_cited_quotes_verified"]),
        "run_quotes_checked": str(run["line_cited_quotes_checked"]),
        "run_refs_verified": str(run["evidence_references_verified"]),
        "run_refs_checked": str(run["evidence_references_checked"]),
        "tests": str(test_count()),
    }


def render(source: str, fills: dict[str, str]) -> str:
    unknown = sorted(set(re.findall(r"\{\{(\w+)\}\}", source)) - set(fills))
    if unknown:
        raise SystemExit(f"unfilled placeholders: {unknown}")
    filled = re.sub(r"\{\{(\w+)\}\}", lambda m: html.escape(fills[m.group(1)]), source)
    # Resolve relative image paths against the source folder.
    return filled.replace("<head>", f'<head>\n<base href="{SOURCE.parent.as_uri()}/">', 1)


def page_count(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf))


def print_pdf(rendered: str) -> bytes:
    from cdp_client import DevTools, find_chrome

    chrome = find_chrome()
    if not chrome:
        raise SystemExit("BLOCKED — Chrome or Chromium was not found")
    with tempfile.TemporaryDirectory(prefix="pbp-writeup-") as temp:
        page = Path(temp) / "writeup.html"
        page.write_text(rendered, encoding="utf-8")
        browser = DevTools(chrome, port=9353)
        try:
            browser.open(page.as_uri(), 1200, 1600, wait_for_ready=False)
            data = browser.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)["data"]
        finally:
            browser.close()
    return base64.b64decode(data)


def preview(pdf_path: Path, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["swift", "-", str(pdf_path), str(out)], input=RENDER_PAGES_SWIFT,
                            capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise SystemExit(f"page rendering failed: {result.stderr[-800:]}")
    return int(result.stdout.strip().splitlines()[-1])


def main(argv: list[str]) -> int:
    fills = values()
    pdf = print_pdf(render(SOURCE.read_text(encoding="utf-8"), fills))
    OUTPUT.write_bytes(pdf)
    pages = page_count(pdf)
    print(f"wrote {OUTPUT.relative_to(PROJECT_ROOT)}: {pages} pages, {len(pdf):,} bytes")
    print("values: " + "; ".join(f"{k}={v}" for k, v in fills.items() if k in ("tests", "recommendation", "citations_verified")))
    if "--preview" in argv:
        rendered = preview(OUTPUT, Path(argv[argv.index("--preview") + 1]))
        print(f"rendered {rendered} page images with PDFKit")
    if not PAGE_RANGE[0] <= pages <= PAGE_RANGE[1]:
        print(f"FAIL — the write-up must be {PAGE_RANGE[0]}–{PAGE_RANGE[1]} pages, not {pages}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
