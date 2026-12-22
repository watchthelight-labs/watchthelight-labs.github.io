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


if __name__ == "__main__":
    unittest.main()
