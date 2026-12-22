# <wtl> project: watchthelight-labs.github.io | file: tests/test_build.py | author: watchthelight </wtl>
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402


class Redirect(unittest.TestCase):
    def test_stub_says_where_it_goes_and_has_a_language(self):
        out = build.redirect_page("https://x.test/a/")
        self.assertIn("<title>Moved to https://x.test/a/</title>", out)
        self.assertIn('<html lang="en">', out)
        self.assertIn('http-equiv="refresh"', out)


class Write(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old, build.DIST = build.DIST, Path(self.tmp.name)
        self.seen = {}

    def tearDown(self):
        build.DIST = self.old
        self.tmp.cleanup()

    def test_percent_encoded_url_becomes_the_decoded_folder(self):
        build.write("/r/a%20b/", "x", self.seen, "t")
        self.assertTrue((build.DIST / "r" / "a b" / "index.html").exists())
        self.assertFalse((build.DIST / "r" / "a%20b").exists())

    def test_plain_paths_are_unchanged(self):
        build.write("/r/x/", "x", self.seen, "t")
        build.write("/404.html", "y", self.seen, "t")
        build.write("/", "z", self.seen, "t")
        for p in ("r/x/index.html", "404.html", "index.html"):
            self.assertTrue((build.DIST / p).exists(), p)

    def test_two_pages_on_one_url_keep_the_first_and_warn(self):
        from sitegen.warn import WARNINGS
        WARNINGS.clear()
        build.write("/r/docs/x/", "first", self.seen, "r docs/x.md")
        build.write("/r/docs/x/", "second", self.seen, "r docs/x/README.md")   # must not abort the build
        self.assertEqual((build.DIST / "r" / "docs" / "x" / "index.html").read_text(), "first")
        self.assertEqual(len(WARNINGS), 1)
        self.assertIn("docs/x/README.md", WARNINGS[0])
        WARNINGS.clear()


class Stubs(unittest.TestCase):
    SITE = {"url": "https://x.test", "renamed": {"old": "new", "gone": "new"}, "merged": ["gone"]}
    URLS = ["/", "/new/", "/new/releases/", "/new/issues/", "/new/issues/3/", "/new/docs/a/", "/other/"]

    def test_a_plain_rename_redirects_every_page(self):
        got = dict(build.stubs(self.SITE, self.URLS))
        for rest in ("", "releases/", "issues/", "issues/3/", "docs/a/"):
            self.assertEqual(got["/old/" + rest], "https://x.test/new/" + rest)

    def test_a_merged_repo_redirects_only_root_and_releases(self):
        got = dict(build.stubs(self.SITE, self.URLS))
        self.assertEqual(got["/gone/"], "https://x.test/new/")
        self.assertEqual(got["/gone/releases/"], "https://x.test/new/releases/")
        self.assertFalse([k for k in got if k.startswith("/gone/") and k not in ("/gone/", "/gone/releases/")])

    def test_other_repos_get_no_stub(self):
        self.assertFalse([k for k in dict(build.stubs(self.SITE, self.URLS)) if "other" in k])


if __name__ == "__main__":
    unittest.main()
