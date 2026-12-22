# <wtl> project: watchthelight-labs.github.io | file: tests/test_render.py | author: watchthelight </wtl>
"""python -m unittest discover -s tests -t ."""
import unittest

from sitegen.render import Pages

SITE = {"url": "https://example.test", "org": "o"}


class Shell(unittest.TestCase):
    def setUp(self):
        self.pages = Pages(SITE, "2026-01-01 00:00 UTC")

    def head(self, html):
        return html.split("<body>")[0]

    def test_text_that_looks_like_a_placeholder_stays_literal(self):
        body = '<div class="a">B</div>'
        for evil in ("{{BODY}}", "{{BUILT}}", "{{PATH}}", "{{SITE}}"):
            out = self.pages.shell("/p/", evil, "d " + evil, body)
            head = self.head(out)
            self.assertNotIn('class="a"', head, evil)
            self.assertIn(evil, head, evil)       # shown as typed
            self.assertIn(body, out)

    def test_body_text_is_not_filled_again(self):
        out = self.pages.shell("/p/", "t", "d", "<p>{{BUILT}} {{TITLE}}</p>")
        self.assertIn("<p>{{BUILT}} {{TITLE}}</p>", out)

    def test_normal_page(self):
        out = self.pages.shell("/p/", "Title & more", "desc", "<main>x</main>")
        self.assertIn("<title>Title &amp; more</title>", out)
        self.assertIn('href="https://example.test/p/"', out)
        self.assertIn("Rebuilt 2026-01-01 00:00 UTC", out)
        self.assertNotIn("{{", out)


if __name__ == "__main__":
    unittest.main()
