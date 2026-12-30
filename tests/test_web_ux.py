"""UX and accessibility requirements for the decision-room dashboard (web/).

These are static and server-level checks that run without a browser. The rendered
page is checked in real headless Chrome by scripts/dashboard_browser_check.py.
"""

import json
import re
import threading
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

import sys  # noqa: E402

sys.path.insert(0, str(ROOT))
from app import create_server, latest_run_record  # noqa: E402
from engine import build_report  # noqa: E402


class Element:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children, self.text = tag, dict(attrs), parent, [], ""

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def ancestors(self):
        node = self.parent
        while node:
            yield node
            node = node.parent


class Tree(HTMLParser):
    VOID = {"meta", "link", "img", "input", "br", "hr", "source"}

    def __init__(self, text):
        super().__init__()
        self.root = Element("#root", [], None)
        self.current = self.root
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs, self.current)
        self.current.children.append(element)
        if tag not in self.VOID:
            self.current = element

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        self.current.text += data

    def all(self, tag=None):
        return [e for e in self.root.walk() if tag is None or e.tag == tag]

    def by_id(self, element_id):
        return next((e for e in self.root.walk() if e.attrs.get("id") == element_id), None)


def outside_template(element):
    return all(a.tag != "template" for a in element.ancestors())


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class DocumentStructureTests(unittest.TestCase):
    def setUp(self):
        self.tree = Tree((WEB / "index.html").read_text(encoding="utf-8"))

    def test_language_viewport_title_and_icon(self):
        html = self.tree.all("html")[0]
        self.assertEqual(html.attrs.get("lang"), "en")
        metas = {m.attrs.get("name"): m.attrs.get("content") for m in self.tree.all("meta")}
        self.assertIn("width=device-width", metas["viewport"])
        self.assertNotIn("user-scalable=no", metas["viewport"])
        self.assertTrue(self.tree.all("title")[0].text.strip())
        icon = next(l for l in self.tree.all("link") if l.attrs.get("rel") == "icon")
        self.assertEqual(icon.attrs["href"], "/icon.svg")

    def test_skip_link_is_first_and_targets_focusable_main(self):
        body = self.tree.all("body")[0]
        first_link = next(e for e in body.walk() if e.tag in ("a", "button", "input", "select"))
        self.assertEqual(first_link.attrs.get("href"), "#main")
        self.assertIn("skip-link", first_link.attrs.get("class", ""))
        main = self.tree.by_id("main")
        self.assertEqual(main.tag, "main")
        self.assertEqual(main.attrs.get("tabindex"), "-1")

    def test_one_of_each_landmark_and_a_labelled_nav(self):
        for tag in ("header", "nav", "main", "footer"):
            self.assertEqual(len([e for e in self.tree.all(tag) if outside_template(e)]), 1, tag)
        self.assertTrue(self.tree.all("nav")[0].attrs.get("aria-label"))

    def test_exactly_one_h1_and_no_skipped_heading_levels(self):
        headings = [e for e in self.tree.root.walk() if re.fullmatch(r"h[1-6]", e.tag) and outside_template(e)]
        self.assertEqual([h.tag for h in headings].count("h1"), 1)
        self.assertEqual(headings[0].tag, "h1")
        levels = [int(h.tag[1]) for h in headings]
        for previous, current in zip(levels, levels[1:]):
            self.assertLessEqual(current - previous, 1, f"heading jumps from h{previous} to h{current}")

    def test_every_section_is_named_by_a_heading(self):
        for section in self.tree.all("section"):
            label = self.tree.by_id(section.attrs.get("aria-labelledby", ""))
            self.assertIsNotNone(label, f"section {section.attrs.get('id')} has no aria-labelledby target")
            self.assertRegex(label.tag, r"h[1-3]")

    def test_nav_links_point_at_sections_that_exist(self):
        links = [a.attrs["href"] for a in self.tree.all("a") if any(p.tag == "nav" for p in a.ancestors())]
        self.assertGreaterEqual(len(links), 8)
        for href in links:
            target = self.tree.by_id(href.lstrip("#"))
            self.assertIsNotNone(target, href)
            self.assertEqual(target.tag, "section", href)

    def test_every_form_control_has_a_visible_label(self):
        labels = {l.attrs.get("for") for l in self.tree.all("label")}
        for control in self.tree.all("input") + self.tree.all("select"):
            self.assertIn(control.attrs.get("id"), labels, control.attrs)

    def test_buttons_have_a_type_and_a_name(self):
        for button in self.tree.all("button"):
            self.assertIn(button.attrs.get("type"), {"button", "submit"})
            self.assertTrue(button.text.strip() or button.attrs.get("aria-label"))

    def test_scrollable_tables_are_keyboard_reachable_named_regions(self):
        wraps = [e for e in self.tree.all("div") if "table-wrap" in e.attrs.get("class", "")]
        self.assertEqual(len(wraps), 2)
        for wrap in wraps:
            self.assertEqual(wrap.attrs.get("tabindex"), "0")
            self.assertEqual(wrap.attrs.get("role"), "region")
            self.assertIsNotNone(self.tree.by_id(wrap.attrs.get("aria-labelledby", "")))
        for table in self.tree.all("table"):
            self.assertTrue(any(c.tag == "caption" for c in table.children))
            self.assertTrue(all(th.attrs.get("scope") == "col" for th in table.walk() if th.tag == "th"))

    def test_live_regions_are_narrow_status_messages(self):
        live = [e for e in self.tree.root.walk() if e.attrs.get("aria-live") or e.attrs.get("role") == "status"]
        self.assertEqual({e.attrs.get("id") for e in live}, {"load-status", "results-count"})

    def test_evidence_trails_use_native_disclosure(self):
        template = self.tree.by_id("claim-template")
        tags = [e.tag for e in template.walk()]
        self.assertIn("details", tags)
        self.assertIn("summary", tags)

    def test_decorative_images_are_hidden_and_no_external_resources_are_loaded(self):
        for image in self.tree.all("img"):
            self.assertEqual(image.attrs.get("alt"), "", "the brand mark sits next to the brand name")
        for element in self.tree.root.walk():
            for attribute in ("src", "href"):
                value = element.attrs.get(attribute, "")
                self.assertNotRegex(value, r"^(https?:)?//", f"external resource: {value}")


class StyleTests(unittest.TestCase):
    def setUp(self):
        self.css = (WEB / "styles.css").read_text(encoding="utf-8")

    def test_visible_focus_style(self):
        rule = re.search(r":focus-visible\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(rule)
        self.assertRegex(rule.group(1), r"outline:\s*3px solid")

    def test_outline_is_never_removed_from_interactive_elements(self):
        for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", self.css):
            if re.search(r"outline:\s*(none|0)\b", body):
                self.assertEqual(selector.strip(), "main:focus", "only the programmatic main focus may drop its outline")

    def test_reduced_motion_disables_smooth_scroll_and_transitions(self):
        block = self.css.split("@media (prefers-reduced-motion: reduce)", 1)[1].split("/* ----", 1)[0]
        self.assertIn("scroll-behavior: auto", block)
        self.assertIn("transition: none", block)
        self.assertIn("animation: none", block)

    def test_every_literal_text_and_background_pair_meets_wcag_aa(self):
        pairs = 0
        for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", self.css):
            background = re.search(r"background:\s*(#[0-9a-fA-F]{6})\b", body)
            colour = re.search(r"(?<!-)color:\s*(#[0-9a-fA-F]{6})\b", body)
            if background and colour:
                pairs += 1
                ratio = contrast(background.group(1), colour.group(1))
                self.assertGreaterEqual(ratio, 4.5, f"{selector.strip()}: {ratio:.2f}:1")
        self.assertGreaterEqual(pairs, 15)

    def test_text_tokens_meet_wcag_aa_on_both_surfaces(self):
        tokens = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", self.css))
        for text in ("ink", "ink-soft", "muted", "forest", "red"):
            for surface in ("paper", "card"):
                self.assertGreaterEqual(contrast(tokens[text], tokens[surface]), 4.5, f"{text} on {surface}")
        self.assertLess(contrast(tokens["coral"], tokens["paper"]), 4.5, "coral must stay decorative")
        self.assertNotRegex(self.css, r"(?<!-)color:\s*var\(--coral\)", "coral is never used as text colour")

    def test_touch_targets_are_at_least_44px(self):
        for selector in (".button", ".section-nav a", ".evidence-trail summary", ".field input, .field select", ".brand"):
            rule = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", self.css)
            self.assertIsNotNone(rule, selector)
            self.assertRegex(rule.group(1), r"min-height:\s*44px", selector)

    def test_phone_layout_stacks_and_unpins_the_header(self):
        phone = self.css.split("@media (max-width: 760px)", 1)[1].split("@media", 1)[0]
        self.assertIn(".topbar { position: static; }", phone)
        self.assertIn("content: attr(data-label)", phone)
        self.assertRegex(phone, r"\.scope-grid, \.claims-grid, \.phase-grid \{ grid-template-columns: 1fr; \}")

    def test_print_layout_hides_controls_and_keeps_items_whole(self):
        printing = self.css.split("@media print", 1)[1]
        self.assertIn(".topbar", printing)
        self.assertIn("break-inside: avoid", printing)


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "app.js").read_text(encoding="utf-8")

    def test_script_never_injects_html_or_evaluates_code(self):
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(forbidden, self.js)

    def test_script_renders_every_part_of_the_decision_story(self):
        for field in ("decision.recommendation", "decision.pilot_status", "decision.production_status",
                      "decision.permitted_scope", "decision.prohibited_scope", "decision.pilot_blocked_by",
                      "decision.stop_conditions", "decision.rules_applied", "decision.policy_basis", "decision.conditions",
                      "report.missing_evidence", "report.policy_controls", "report.perspectives", "report.limitations",
                      "report.methodology", "report.vendor_questions", "report.evidence_register",
                      "integrity.evidence_sha256", "integrity.ledger_sha256", "integrity.citations_verified",
                      "claim.claim_source.source", "claim.would_change_assessment", "claim.missing_evidence",
                      "acceptance_criterion", "evidence_required", "/api/run"):
            self.assertIn(field, self.js, field)

    def test_recommendation_is_never_hard_coded(self):
        for verdict in ("APPROVE WITH CONDITIONS", "REJECT", "APPROVE\""):
            self.assertNotIn(verdict, self.js)
            self.assertNotIn(verdict, (WEB / "index.html").read_text(encoding="utf-8"))

    def test_absence_and_effect_labels_cover_every_value_in_the_report(self):
        report = build_report()
        effects = {e["effect"] for c in report["claims"] for e in c["evidence"]}
        effects |= {f["effect"] for p in report["policy_controls"] for f in p["findings"]}
        for effect in effects:
            self.assertRegex(self.js, rf"\b{effect}:\s*\"", effect)
        for absence in {m["absence_type"] for m in report["missing_evidence"]}:
            self.assertRegex(self.js, rf"\b{absence}:\s*\"", absence)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_run_endpoint_serves_the_verified_decision_room_run(self):
        with urlopen(f"{self.base}/api/run", timeout=5) as response:
            run = json.load(response)
        self.assertTrue(run["available"])
        self.assertEqual(run["verification"]["result"], "PASS")
        self.assertIn("NON-FINAL", run["record"]["status"])
        decision = build_report()["decision"]
        self.assertEqual(run["record"]["deterministic_verdict"]["recommendation"], decision["recommendation"])
        self.assertEqual(run["record"]["deterministic_verdict"]["pilot_status"], decision["pilot_status"])

    def test_run_endpoint_reports_absence_without_a_run(self):
        import tempfile
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(latest_run_record(Path(empty)), {"available": False})

    def test_icon_is_served_and_matches_the_plugin_icon(self):
        with urlopen(f"{self.base}/icon.svg", timeout=5) as response:
            self.assertIn("svg", response.headers["Content-Type"])
            served = response.read()
        self.assertEqual(served, (ROOT / "proof-before-promise-plugin" / "assets" / "icon.svg").read_bytes())


if __name__ == "__main__":
    unittest.main()
