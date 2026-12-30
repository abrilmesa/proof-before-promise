"""Phase 4B review fixes: responsive navigation, no-JavaScript behaviour, print layout,
and labels that say exactly where dashboard text comes from."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from engine import build_report  # noqa: E402


def css_rule(css: str, selector: str) -> str:
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert match, f"no rule for {selector}"
    return match.group(1)


def media_block(css: str, query: str) -> str:
    return css.split(query, 1)[1].split("\n}\n", 1)[0]


class ResponsiveNavigationTests(unittest.TestCase):
    def setUp(self):
        self.css = (WEB / "styles.css").read_text(encoding="utf-8")

    def test_section_links_wrap_instead_of_scrolling_sideways(self):
        self.assertIn("flex-wrap: wrap", css_rule(self.css, ".section-nav ul"))
        self.assertNotIn("overflow-x", css_rule(self.css, ".section-nav"))

    def test_header_is_not_sticky_once_the_links_wrap(self):
        self.assertIn(".topbar { position: static; }", media_block(self.css, "@media (max-width: 980px)"))

    def test_browser_check_covers_true_phone_widths_with_devtools(self):
        script = (ROOT / "scripts" / "dashboard_browser_check.py").read_text(encoding="utf-8")
        self.assertIn("TRUE_WIDTHS = (320, 390, 768, 1440)", script)
        self.assertIn("Emulation.setDeviceMetricsOverride", (ROOT / "scripts" / "cdp_client.py").read_text(encoding="utf-8"))
        for check in ("hiddenLinks", "prefers-reduced-motion", "setScriptExecutionDisabled", 'media="print"', 'press("Tab")'):
            self.assertIn(check, script, check)


class NoJavaScriptTests(unittest.TestCase):
    def setUp(self):
        self.html = (WEB / "index.html").read_text(encoding="utf-8")
        self.head, self.body = self.html.split("</head>", 1)

    def test_static_heading_never_claims_to_be_loading(self):
        heading = re.search(r'<h1[^>]*id="recommendation"[^>]*>(.*?)</h1>', self.html).group(1)
        self.assertNotIn("Loading", heading)
        self.assertNotIn("APPROVE", heading)

    def test_head_noscript_hides_every_shell_that_only_javascript_fills(self):
        style = re.search(r"<noscript>\s*<style>(.*?)</style>\s*</noscript>", self.head, re.S).group(1)
        for selector in (".topbar-actions", ".section-nav", ".scope-grid", ".status-panel", "#load-status",
                         "#pilot-line", "main > section:not(#decision)"):
            self.assertIn(selector, style)

    def test_notice_sits_under_the_heading_and_links_to_the_raw_data(self):
        decision = self.body.split('id="decision"', 1)[1].split("</section>", 1)[0]
        notice = re.search(r"<noscript>(.*?)</noscript>", decision, re.S).group(1)
        self.assertIn("needs JavaScript to show the assessment", notice)
        self.assertIn("No recommendation is shown", notice)
        self.assertIn('href="/api/report"', notice)
        self.assertIn('href="/api/run"', notice)
        self.assertLess(self.html.index('id="recommendation"'), self.html.index("needs JavaScript"))


class PrintLayoutTests(unittest.TestCase):
    def test_status_facts_print_in_two_columns(self):
        printing = (WEB / "styles.css").read_text(encoding="utf-8").split("@media print", 1)[1]
        self.assertIn(".status-list { grid-template-columns: 1fr 1fr;", printing)
        self.assertIn(".status-list .fact", printing.split("break-inside: avoid", 1)[0].rsplit("\n", 1)[-1])


class ProvenanceLabelTests(unittest.TestCase):
    """The dashboard must say where its text comes from, and those statements must stay true."""

    def setUp(self):
        self.js = (WEB / "app.js").read_text(encoding="utf-8")
        self.html = (WEB / "index.html").read_text(encoding="utf-8")
        self.report = build_report()
        self.all_met = build_report(satisfied=[c["id"] for c in self.report["decision"]["conditions"]])

    def test_pilot_status_is_shown_beside_the_recommendation(self):
        self.assertRegex(self.html, r'id="recommendation"[^>]*>[^<]*</h1>\s*<p class="pilot-line" id="pilot-line">')
        self.assertIn('"Pilot cannot start yet"', self.js)
        self.assertRegex(self.js, r"pilotLine\.replaceChildren\([\s\S]*decision\.pilot_status")

    def test_perspectives_are_labelled_as_fixed_engine_text_and_really_are_fixed(self):
        self.assertIn("fixed text in the engine", self.html)
        self.assertIn("actual output of the four Claude agents", self.html)
        self.assertEqual(self.all_met["perspectives"], self.report["perspectives"])

    def test_risk_rating_is_labelled_as_not_computed_and_really_is_fixed(self):
        self.assertIn('"Reviewer risk rating"', self.js)
        self.assertIn("not computed from the evidence", self.js)
        self.assertEqual(self.all_met["executive_summary"]["risk_level"], self.report["executive_summary"]["risk_level"])

    def test_run_summary_is_built_from_the_record_not_hard_coded(self):
        self.assertIn("record.steps.filter", self.js)
        self.assertNotIn("advocate, skeptic, decision officer, and claim auditor", self.js)

    def test_unsupported_status_looks_different_from_missing_information(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        unsupported = css_rule(css, ".status-unsupported")
        self.assertNotIn(".status-unsupported", css.split(".status-missing-information", 1)[1].split("{", 1)[0])
        self.assertIn("dashed", unsupported)


if __name__ == "__main__":
    unittest.main()
