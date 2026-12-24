# <wtl> project: watchthelight-labs.github.io | file: tests/test_a11y.py | author: watchthelight </wtl>
"""Contrast, keyboard focus and landmarks of the generated site. WCAG 2.x AA: 4.5:1 for normal text."""
import re
import unittest
from pathlib import Path

from sitegen.render import Pages

SRC = Path(__file__).resolve().parents[1] / "src"
CSS = (SRC / "style.css").read_text(encoding="utf-8")
VARS = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", CSS))


def lum(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Contrast(unittest.TestCase):
    def test_text_colours_pass_aa_on_every_background(self):
        for fg in ("mute", "dim", "text", "head", "sage", "sage-hi", "amber"):
            for bg in ("bg", "panel", "panel-2"):
                self.assertGreaterEqual(ratio(VARS[fg], VARS[bg]), 4.5, f"--{fg} on --{bg}")

    def test_the_checker_can_fail(self):
        self.assertLess(ratio("#5a5e66", VARS["bg"]), 4.5)     # the old --mute


class Focus(unittest.TestCase):
    def test_heading_anchors_show_when_they_have_focus(self):
        rules = [m for m in re.findall(r"([^{}]+)\{([^}]*)\}", CSS) if ".anchor:focus" in m[0] or "focus-within" in m[0]]
        self.assertTrue(any("opacity: 1" in body for _, body in rules), rules)

    def test_skip_link_is_hidden_until_it_has_focus(self):
        self.assertRegex(CSS, r"\.skip:focus")


class TargetSize(unittest.TestCase):
    """WCAG 2.5.8: a link on its own line needs 24 px. Line height is 1.65 times the font size."""

    def height(self, selector, font):
        pads = [float(m.group(1)) for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", CSS) if sel.strip().split("\n")[-1].strip() == selector
                for m in [re.search(r"(?<![\w-])padding:\s*(\d+)(?:px)?(?: 0)?;", body)] if m]
        return font * 1.65 + 2 * (pads[-1] if pads else 0)

    def test_small_links_are_at_least_24_px_high(self):
        for selector, font in ((".mark", 14), (".nav a", 13), (".links a", 12), (".side-nav a", 12), (".side-docs summary", 12),
                               (".side-docs a", 12), (".side .gh", 12), (".crumbs a", 12)):
            if selector == ".mark":
                body = re.search(r"\n\.mark \{([^}]*)\}", CSS).group(1)
                self.assertGreaterEqual(font * 1.65 + 2 * int((re.search(r"padding: (\d+)px 0", body) or [0, 0])[1]), 24, selector)
            else:
                self.assertGreaterEqual(self.height(selector, font), 24, selector)


class Landmarks(unittest.TestCase):
    SITE = {"url": "https://x.test", "org": "o", "about": {"description": "d", "paragraphs": ["p"], "contact": []}}
    REPO = {"name": "r", "slug": "r", "description": "d", "language": None, "license": None, "pushed": None, "release": None,
            "stars": 0, "docs": {}, "issues": [], "releases": [], "url": "https://github.com/o/r"}

    def setUp(self):
        self.p = Pages(self.SITE, "now")

    def check(self, html):
        self.assertIn('href="#main"', html)
        self.assertRegex(html, r'<a class="skip" href="#main">')
        mains = re.findall(r"<main\b[^>]*>", html)
        self.assertTrue(mains)
        for m in mains:
            self.assertIn('id="main"', m)
            self.assertIn('tabindex="-1"', m)

    def test_pages_have_a_skip_link_and_a_target(self):
        self.check(self.p.about())
        self.check(self.p.not_found())

    def test_the_404_page_is_not_indexed(self):
        self.assertIn('<meta name="robots" content="noindex">', self.p.not_found())
        self.assertNotIn("noindex", self.p.about())
        self.check(self.p.repo_page(self.REPO, "<p>x</p>"))

    def test_copy_button_is_announced(self):
        self.assertIn('aria-live="polite"', self.p.repo_page(self.REPO, "x"))


class ProseLinks(unittest.TestCase):
    def rules(self, needle):
        return [body for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", CSS) if needle in sel]

    def test_links_in_running_text_are_underlined(self):
        """the link colour is barely lighter than the text, so colour alone does not tell them apart"""
        self.assertTrue(any("underline" in b and "none" not in b for b in self.rules(".prose p a")))

    def test_clone_line_wraps_instead_of_hiding_the_name(self):
        body = " ".join(self.rules(".clone code"))
        self.assertNotIn("nowrap", body)
        self.assertIn("overflow-wrap", body)


if __name__ == "__main__":
    unittest.main()
