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

    def test_a_page_whose_folder_would_be_a_file_is_left_out(self):
        from sitegen.warn import WARNINGS
        WARNINGS.clear()
        (build.DIST / "r").mkdir()
        (build.DIST / "r" / "og.png").write_bytes(b"png")
        self.assertFalse(build.write("/r/og.png/", "x", self.seen, "r og.png.md"))
        self.assertFalse(build.write("/r/og.png/deeper/", "x", self.seen, "r og.png/deeper.md"))
        self.assertEqual((build.DIST / "r" / "og.png").read_bytes(), b"png")
        self.assertEqual(len(WARNINGS), 2)
        WARNINGS.clear()

    def test_clashes_names_only_the_files_of_the_build(self):
        for url in ("/r/og.png/", "/r/og.png/x/", "/r/og.png%2Fx/"):
            self.assertTrue(build.clashes(url), url)
        for url in ("/r/", "/r/docs/og.png/", "/r/og.png.txt/", "/og.png/", "/r/docs/"):
            self.assertFalse(build.clashes(url), url)


class Names(unittest.TestCase):
    SITE = {"groups": [{"title": "G", "repos": ["a", "b"]}], "featured": {"next": "A {release:a} and {release:c} work."},
            "renamed": {"old": "a", "older": "d"}, "merged": ["old", "stray"]}

    def test_every_name_that_is_not_live_is_named(self):
        got = build.unknown_names(self.SITE, {"a"})
        self.assertEqual(got, ['site.json groups "G": b is not a public repo', "site.json featured next: c is not a public repo",
                               'site.json renamed "older": the new name d is not a public repo', "site.json merged: stray has no entry in renamed"])

    def test_a_site_json_that_matches_is_quiet(self):
        self.assertEqual(build.unknown_names(self.SITE, {"a", "b", "c", "d"}) , ["site.json merged: stray has no entry in renamed"])
        ok = dict(self.SITE, merged=["old"])
        self.assertEqual(build.unknown_names(ok, {"a", "b", "c", "d"}), [])

    def test_every_merged_name_of_the_real_site_json_is_renamed(self):
        import json
        site = json.loads((build.ROOT / "site.json").read_text(encoding="utf-8"))
        self.assertEqual([n for n in site["merged"] if n not in site["renamed"]], [])


class Stubs(unittest.TestCase):
    SITE = {"url": "https://x.test", "org": "o", "renamed": {"old": "new", "gone": "new"}, "merged": ["gone"]}
    URLS = ["/", "/new/", "/new/releases/", "/new/issues/", "/new/issues/3/", "/new/docs/a/", "/other/"]

    def test_a_plain_rename_redirects_every_page(self):
        got = dict(build.stubs(self.SITE, self.URLS))
        for rest in ("", "releases/", "issues/", "issues/3/", "docs/a/"):
            self.assertEqual(got["/old/" + rest], "https://x.test/new/" + rest)

    def test_a_merged_repo_redirects_only_root_and_releases(self):
        got = dict(build.stubs(self.SITE, self.URLS))
        self.assertEqual(got["/gone/"], "https://x.test/new/")
        self.assertEqual(got["/gone/releases/"], "https://github.com/o/gone/releases")   # not in the new repo
        self.assertFalse([k for k in got if k.startswith("/gone/") and k not in ("/gone/", "/gone/releases/")])

    def test_other_repos_get_no_stub(self):
        self.assertFalse([k for k in dict(build.stubs(self.SITE, self.URLS)) if "other" in k])


if __name__ == "__main__":
    unittest.main()
