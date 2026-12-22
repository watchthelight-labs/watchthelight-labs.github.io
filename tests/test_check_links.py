# <wtl> project: watchthelight-labs.github.io | file: tests/test_check_links.py | author: watchthelight </wtl>
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(files):
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            f = Path(d) / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "tools" / "check_links.py"), d],
                              capture_output=True, text=True)


class Target(unittest.TestCase):
    def test_a_link_to_a_page_with_a_space_in_its_name_is_found(self):
        r = run({"index.html": '<a href="/r/a%20b/">x</a>', "r/a b/index.html": "<h1>p</h1>"})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_link_to_a_page_that_is_missing_still_fails(self):
        r = run({"index.html": '<a href="/r/a%20b/">x</a>', "r/c/index.html": "<h1>p</h1>"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("missing page", r.stdout)

    def test_a_plain_link_is_found(self):
        r = run({"index.html": '<a href="/r/c/">x</a>', "r/c/index.html": "<h1>p</h1>"})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_an_anchor_with_an_escape_is_found(self):
        r = run({"index.html": '<a href="/r/#1.0%2B1">x</a><a href="/r/#a&amp;b">y</a>', "r/index.html": '<h1 id="1.0+1">p</h1><i id="a&amp;b"></i>'})
        self.assertNotIn("missing anchor", r.stdout)


class LeavingTheSite(unittest.TestCase):
    """a link to our own GitHub pages has to carry the class "ext"; "ext" inside its address is not that"""
    def page(self, tag):
        return run({"index.html": "<p>home</p>", "r/index.html": tag})

    def test_an_address_with_ext_in_it_is_not_marked(self):
        r = self.page('<a href="https://github.com/watchthelight-labs/r/blob/main/context.py">x</a>')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("unmarked github link", r.stdout)

    def test_the_class_marks_it(self):
        r = self.page('<a class="gh ext" href="https://github.com/watchthelight-labs/r/blob/main/a.py">x</a>')
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
