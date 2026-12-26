# <wtl> project: watchthelight-labs.github.io | file: tests/test_end_to_end.py | author: watchthelight </wtl>
"""One whole build against a made-up GitHub, then the link checker on what came out."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build
from sitegen import fetch
from sitegen.warn import WARNINGS

ROOT = Path(__file__).resolve().parents[1]
T = "2026-01-01T00:00:00Z"
ORG = "watchthelight-labs"
GH = f"https://github.com/{ORG}"


def repo(name, **kw):
    return {"name": name, "default_branch": "main", "private": False, "archived": False, "has_issues": True, "html_url": f"{GH}/{name}",
            "description": f"about {name}", "language": "C", "license": {"spdx_id": "ISC"}, "stargazers_count": 1, "pushed_at": T, "topics": [], **kw}


def body(html):
    return f'<div id="file"><article class="markdown-body">{html}</article></div>'


def issue(n, **kw):
    return {"number": n, "title": f"title {n}", "state": "open", "html_url": f"{GH}/Norm/issues/{n}", "comments": 0, "user": {"login": "someone"},
            "created_at": T, "updated_at": T, "labels": [{"name": "bug"}], "body_html": "<p>text</p>", **kw}


def release(tag, **kw):
    return {"tag_name": tag, "name": "", "published_at": T, "prerelease": False, "draft": False, "html_url": f"{GH}/Norm/releases/tag/{tag}", "body_html": "<p>notes</p>",
            "assets": [{"name": "a.zip", "size": 10, "browser_download_url": f"{GH}/Norm/releases/download/{tag}/a.zip", "download_count": 2}], **kw}


README = (f'<h1>Norm</h1><a id="user-content-use" class="anchor" href="#use"></a><h2>Use</h2><p><a href="docs/a.md#part">doc</a> <a href="src/main.c">code</a> '
          f'<a href="{GH}/Norm/issues/1">issue</a> <a href="{GH}/Norm/pull/2">change</a> <a href="{GH}/Norm/issues/99">gone</a> <a href="{GH}/Norm/blob/main/none.md">no page</a> '
          f'<a href="../../elsewhere">up</a> <a href="{GH}/Norm/releases/tag/v1">v1</a> <a href="https://example.org/">other</a> <img src="pic.png">'
          f'<a href="{GH}/Norm/issues/01">zero</a> <a href="og.png.md">clash</a> <a href="{GH}/Quiet/issues">no issues</a> <a href="{GH}/Quiet/releases">no releases</a> <a href="{GH}/Quiet/releases/tag/v1">no tag</a></p>')
FILES = {"docs/a.md": '<h2><a id="user-content-part" class="anchor" href="#part"></a>Part</h2>', "docs/README.md": "<p>folder text</p>", "docs.md": "<p>same address</p>", "Upper.MD": "<p>x</p>", "og.png.md": "<p>a file</p>"}
ANSWERS = {
    f"/orgs/{ORG}/repos": [repo("Norm"), repo("Old", archived=True), repo("Secret-One", private=True), repo("Shy"), repo("Quiet", has_issues=False, language=None, license=None),
                            *(repo(n, has_issues=False) for n in ("research", "agents", "watchthelight-labs.github.io"))],
    "/repos/%s/Norm/releases" % ORG: [release("v2", draft=True), release("v1"), release("v0", prerelease=True)],
    "/repos/%s/Norm/issues" % ORG: [issue(1, comments=1), issue(2, pull_request={}), issue(3, state="closed", title="<b>3</b>")],
    "/repos/%s/Norm/issues/1/comments" % ORG: [{"user": {"login": "other"}, "created_at": T, "html_url": f"{GH}/Norm/issues/1#issuecomment-7", "body_html": "<h1>big</h1><p>see SECRET-one</p>"}],
}


def get(gh, path, accept=fetch.JSON, raw=False):
    gh.calls += 1
    where, _, query = path.partition("?")
    parts = where.split("/")
    assert not {"Old", "Secret-One", "Shy"} & set(parts), f"asked for a repo that is not shown: {path}"
    if where in ANSWERS:
        return ANSWERS[where] if "page=1" in query.split("&") else []
    if "/git/trees/" in where:
        names = ["README.md", "src/main.c", "logs/x.md", *FILES] if parts[3] == "Norm" else ["main.c"]
        return {"tree": [{"path": p, "type": "blob"} for p in names] + [{"path": "dir.md", "type": "tree"}]}
    if where.endswith("/readme"):
        return body(README) if parts[3] == "Norm" else None
    if "/contents/" in where:
        return body(FILES[where.split("/contents/")[1]])
    if parts[3] != "Norm" and where.endswith("/releases"):
        return []
    raise AssertionError(f"nobody should ask for {path}")


class WholeBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.tmp.name) / "dist"
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        site.update(hidden=["Shy", "watchthelight-labs.github.io"], renamed={"Was": "Norm", "Gone": "Norm"}, merged=["Gone"])
        (Path(cls.tmp.name) / "site.json").write_text(json.dumps(site), encoding="utf-8")
        WARNINGS.clear()
        cls.out = io.StringIO()
        with mock.patch.object(fetch.GitHub, "get", get), mock.patch.object(fetch.GitHub, "_gh_token", return_value=""), \
                mock.patch.object(build, "ROOT", Path(cls.tmp.name)), mock.patch.object(build, "DIST", cls.dist), \
                mock.patch.object(sys, "argv", ["build.py"]), mock.patch.dict(os.environ, {"WTL_PRIVATE_NAMES": "wtlnvidiagfx, secret-one"}), \
                contextlib.redirect_stdout(cls.out), contextlib.redirect_stderr(cls.out):
            build.main()
        cls.warnings = list(WARNINGS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def page(self, path):
        return (self.dist / path / "index.html").read_text(encoding="utf-8")

    def test_exactly_these_pages_exist(self):
        pages = sorted(f.relative_to(self.dist).as_posix().removesuffix("index.html") for f in self.dist.rglob("*.html"))
        norm = ["Norm/", "Norm/Upper/", "Norm/docs/", "Norm/docs/a/", "Norm/issues/", "Norm/issues/1/", "Norm/issues/3/", "Norm/releases/"]
        was = [p.replace("Norm", "Was", 1) for p in norm]
        self.assertEqual(pages, sorted(["", "404.html", "about/", "Quiet/", "research/", "agents/", "site/", "Gone/", "Gone/releases/", *norm, *was]))

    def test_the_list_for_the_profile(self):
        rows = json.loads((self.dist / "repos.json").read_text(encoding="utf-8"))
        self.assertEqual([(r["name"], r["release"]) for r in rows], [("Norm", "v1"), ("Quiet", None), ("research", None), ("agents", None)])

    def test_the_sitemap_names_every_page_that_is_not_a_redirect(self):
        text = (self.dist / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(text.count("<loc>"), 14)
        self.assertNotIn("/Was/", text)

    def test_links_in_the_readme(self):
        text = self.page("Norm")
        for want in ('href="/Norm/docs/a/#part"', 'href="/Norm/issues/1/"', 'href="/Norm/releases/#v1"', 'id="use"',
                     f'src="https://raw.githubusercontent.com/{ORG}/Norm/main/pic.png"'):
            self.assertIn(want, text)
        for out in (f"{GH}/Norm/blob/main/src/main.c", f"{GH}/Norm/pull/2", f"{GH}/Norm/issues/99", f"{GH}/Norm/blob/main/none.md", f"{GH}/Norm", "https://example.org/",
                    f"{GH}/Norm/blob/main/og.png.md", f"{GH}/Norm/issues/01", f"{GH}/Quiet/issues", f"{GH}/Quiet/releases", f"{GH}/Quiet/releases/tag/v1"):
            self.assertRegex(text, rf'<a href="{out}" class="ext" target="_blank" rel="noopener[^"]*">')

    def test_drafts_pulls_and_logs_are_left_out(self):
        self.assertNotIn("v2", self.page("Norm/releases"))
        self.assertNotIn("title 2", self.page("Norm/issues"))
        self.assertIn("(1 open)", self.page("Norm"))

    def test_a_title_is_text(self):
        self.assertIn("&lt;b&gt;3&lt;/b&gt;", self.page("Norm/issues/3"))
        self.assertNotIn("<b>3</b>", self.page("Norm/issues/3"))

    def test_the_private_name_is_reported_but_not_printed(self):
        hits = [w for w in self.warnings if "must stay private" in w]
        self.assertEqual(hits, ["Norm/issues/1/index.html: 1 mention(s) of name no. 2 in WTL_PRIVATE_NAMES, which must stay private"])
        self.assertFalse([w for w in self.warnings if "is OFF" in w])
        self.assertNotIn("secret-one", self.out.getvalue().lower())

    def test_the_double_address_is_reported(self):
        self.assertEqual(len([w for w in self.warnings if "two pages want /Norm/docs/" in w]), 1)
        self.assertEqual(len([w for w in self.warnings if "og.png.md" in w]), 1)
        self.assertNotIn("/Norm/og.png/", self.page("Norm"))
        self.assertEqual((self.dist / "Norm" / "og.png").read_bytes()[:4], b"\x89PNG")
        self.assertEqual(len([w for w in self.warnings if not w.startswith("site.json")]), 3)

    def test_a_name_in_site_json_that_is_not_live_is_named_and_the_build_goes_on(self):
        named = [w for w in self.warnings if w.startswith("site.json")]
        self.assertIn('site.json groups "macOS graphics": WTLIntelGfx is not a public repo', named)
        self.assertEqual(len([w for w in named if w.startswith('site.json groups "macOS graphics": ***')]), 1)   # WTLNvidiaGfx is on the private list
        self.assertTrue((self.dist / "index.html").exists())

    def test_a_private_name_in_site_json_is_not_printed_by_the_warning_about_it(self):
        """WTLNvidiaGfx is in site.json and in the private list of this build: the warning names the entry without the name"""
        self.assertNotIn("wtlnvidiagfx", self.out.getvalue().lower())
        self.assertIn("***", [w for w in self.warnings if w.startswith("site.json")][0])

    def test_the_link_checker_accepts_it(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_links.py"), str(self.dist)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("missing anchor", r.stdout)


def guard_warnings(env):
    """the warnings of a whole build run with exactly this environment (no names unless env has them)"""
    with tempfile.TemporaryDirectory() as tmp:
        site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        site.update(hidden=["Shy", "watchthelight-labs.github.io"], renamed={}, merged=[])
        (Path(tmp) / "site.json").write_text(json.dumps(site), encoding="utf-8")
        WARNINGS.clear()
        with mock.patch.object(fetch.GitHub, "get", get), mock.patch.object(fetch.GitHub, "_gh_token", return_value=""), \
                mock.patch.object(build, "ROOT", Path(tmp)), mock.patch.object(build, "DIST", Path(tmp) / "dist"), \
                mock.patch.object(sys, "argv", ["build.py"]), mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            build.main()
        return [w for w in WARNINGS if "WTL_PRIVATE_NAMES" in w]


class GuardOff(unittest.TestCase):
    def test_a_build_in_actions_without_names_says_so_once(self):
        found = guard_warnings({"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push"})
        self.assertEqual(len(found), 1)
        self.assertIn("OFF", found[0])

    def test_a_pull_request_has_no_secret_and_says_nothing(self):
        self.assertEqual(guard_warnings({"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "pull_request"}), [])

    def test_a_local_build_or_a_list_is_quiet(self):
        self.assertEqual(guard_warnings({}), [])
        self.assertEqual(guard_warnings({"GITHUB_ACTIONS": "true", "WTL_PRIVATE_NAMES": "nothing-here"}), [])


if __name__ == "__main__":
    unittest.main()
