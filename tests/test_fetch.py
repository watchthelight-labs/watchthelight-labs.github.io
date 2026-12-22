# <wtl> project: watchthelight-labs.github.io | file: tests/test_fetch.py | author: watchthelight </wtl>
import email.message
import io
import unittest
import urllib.error
from unittest import mock

from sitegen import fetch
from sitegen.warn import WARNINGS

REPO = {"name": "a", "default_branch": "main", "private": False, "archived": False, "html_url": "https://github.com/o/a",
        "description": "d", "language": "C", "license": None, "stargazers_count": 0, "pushed_at": "2026-01-01T00:00:00Z"}


def http_error(code, body=b"{}", **headers):
    h = email.message.Message()
    for k, v in headers.items():
        h[k.replace("_", "-")] = str(v)
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(body))


class Fake:
    """Stands in for GitHub.get: answers by path, counts calls."""
    def __init__(self, tree, repos=(REPO,), contents=None):
        self.tree, self.repos, self.contents = tree, list(repos), contents or {}

    def get(self, gh, path, accept=fetch.JSON, raw=False):
        gh.calls += 1
        if "/orgs/" in path:
            return self.repos if "page=1" in path else []
        if "/git/trees/" in path:
            return self.tree
        if path.endswith("/readme"):
            return "<article class=\"markdown-body\">readme</article>"
        if "/contents/" in path:
            v = self.contents[path.split("/contents/")[1].split("?")[0].replace("%2F", "/")]
            if isinstance(v, Exception):
                raise v
            return f'<article class="markdown-body">{v}</article>'
        return []


def run(fake, **kw):
    WARNINGS.clear()
    with mock.patch.object(fetch.GitHub, "get", lambda gh, path, accept=fetch.JSON, raw=False: fake.get(gh, path, accept, raw)), mock.patch.object(fetch.GitHub, "_gh_token", return_value=""):
        return fetch.collect("o", set(), **kw)


def blobs(*paths):
    return {"tree": [{"path": p, "type": "blob"} for p in paths]}


class Collect(unittest.TestCase):
    def test_one_unreadable_file_does_not_fail_the_build(self):
        fake = Fake(blobs("README.md", "docs/big.md", "docs/ok.md"),
                    contents={"docs/big.md": http_error(403), "docs/ok.md": "fine"})
        repos, _ = run(fake)
        docs = repos[0]["docs"]
        self.assertEqual(sorted(docs), ["docs/big.md", "docs/ok.md"])
        self.assertEqual(docs["docs/ok.md"], "fine")
        self.assertIn("https://github.com/o/a/blob/main/docs/big.md", docs["docs/big.md"])
        self.assertEqual(repos[0]["stubbed"], ["docs/big.md"])
        self.assertEqual(len(WARNINGS), 1)
        self.assertIn("docs/big.md", WARNINGS[0])

    def test_the_api_s_own_too_large_answer_is_a_stub_too(self):
        err = http_error(403, b'{"message":"This file is too large","errors":[{"code":"too_large"}]}')
        repos, _ = run(Fake(blobs("README.md", "docs/big.md"), contents={"docs/big.md": err}))
        self.assertEqual(repos[0]["stubbed"], ["docs/big.md"])

    def test_the_too_large_answer_counts_under_any_status(self):
        """GitHub has answered a file it will not render with other codes than 403; its own word for it is the sign"""
        for code in (413, 422):
            err = http_error(code, b'{"message":"too_large"}')
            repos, _ = run(Fake(blobs("README.md", "docs/big.md"), contents={"docs/big.md": err}))
            self.assertEqual(repos[0]["stubbed"], ["docs/big.md"], code)

    def test_any_other_error_on_a_file_fails_the_build(self):
        """only a file that is too large may become a stub; a server error that outlived its retries or a refused token must not
        publish a site with its documents replaced"""
        for err in (http_error(500), http_error(502), http_error(503), http_error(401), http_error(400),
                    http_error(403, b'{"message":"You have exceeded a secondary rate limit"}')):
            fake = Fake(blobs("README.md", "docs/a.md"), contents={"docs/a.md": err})
            with self.assertRaises(urllib.error.HTTPError, msg=str(err.code)):
                run(fake)

    def test_a_rate_limit_on_a_file_fails_the_build(self):
        for err in (http_error(403, x_ratelimit_remaining=0, x_ratelimit_reset=9999999999),
                    http_error(429, retry_after=5000)):
            fake = Fake(blobs("README.md", "docs/a.md"), contents={"docs/a.md": err})
            with self.assertRaises(urllib.error.HTTPError, msg=str(err.code)):
                run(fake)

    def test_a_private_repo_is_never_built(self):
        secret = dict(REPO, name="hidden-one", private=True)
        repos, _ = run(Fake(blobs("README.md"), repos=(REPO, secret)))
        self.assertEqual([r["name"] for r in repos], ["a"])

    def test_only_public_repos_are_asked_for(self):
        asked = []
        fake = Fake(blobs("README.md"))
        orig = fake.get
        fake.get = lambda gh, path, *a, **k: (asked.append(path), orig(gh, path, *a, **k))[1]
        run(fake)
        self.assertTrue([p for p in asked if "/orgs/o/repos" in p and "type=public" in p], asked)

    def test_a_clean_run_is_quiet(self):
        repos, _ = run(Fake(blobs("README.md", "docs/ok.md"), contents={"docs/ok.md": "fine"}))
        self.assertEqual(WARNINGS, [])
        self.assertEqual(repos[0]["stubbed"], [])

    def test_a_cut_off_or_missing_file_tree_of_a_repo_with_a_readme_fails_the_build(self):
        """the docs would vanish and their links turn into GitHub links, with nothing to show it; the old site stays up"""
        for tree in ({"tree": [{"path": "README.md", "type": "blob"}], "truncated": True}, None):
            with self.assertRaises(RuntimeError, msg=str(tree)):
                run(Fake(tree))

    def test_a_cut_off_or_missing_file_tree_of_a_repo_without_one_is_reported(self):
        """an empty repo answers 409 for its tree and 404 for its README"""
        for tree in ({"tree": [], "truncated": True}, None):
            fake = Fake(tree)
            orig = fake.get
            fake.get = lambda gh, path, *a, **k: None if path.endswith("/readme") else orig(gh, path, *a, **k)
            repos, _ = run(fake)
            self.assertEqual(len(WARNINGS), 1, tree)
            self.assertEqual(repos[0]["docs"], {})

    def test_a_repo_that_vanishes_during_the_build_fails_it(self):
        """a 404 or 409 comes back as None: an empty answer for these would publish a half-empty page as if all was well"""
        issue = {"number": 1, "title": "t", "state": "open", "html_url": "https://github.com/o/a/issues/1", "comments": 1,
                 "user": {"login": "u"}, "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}
        for part in ("/releases", "/issues?", "/comments", "/readme"):
            fake = Fake(blobs("README.md"))
            orig = fake.get
            fake.get = lambda gh, path, *a, **k: (None if part in path else [issue] if "/issues?" in path and "page=1" in path else orig(gh, path, *a, **k))
            with self.assertRaises(RuntimeError, msg=part):
                run(fake)

    def test_an_issue_or_comment_without_a_user_is_by_ghost(self):
        """GitHub leaves the user out of imported items; that must not stop the build"""
        t = "2026-01-01T00:00:00Z"
        base = {"state": "open", "html_url": "https://github.com/o/a/issues/1", "created_at": t, "updated_at": t, "title": "t"}
        issues = [dict(base, number=1, comments=1, user=None), dict(base, number=2, comments=0, user={"login": "real"})]
        fake = Fake(blobs("README.md"))
        orig = fake.get
        fake.get = lambda gh, path, *a, **k: (issues if "/issues?" in path and "page=1" in path
                                              else [{"user": None, "created_at": t, "html_url": "x#issuecomment-1"}] if path.endswith("/comments?per_page=100&page=1")
                                              else orig(gh, path, *a, **k))
        got = run(fake)[0][0]["issues"]
        self.assertEqual([i["user"] for i in got], ["ghost", "real"])
        self.assertEqual(got[0]["comments"][0]["user"], "ghost")

    def test_a_repo_without_a_readme_is_fine(self):
        fake = Fake(blobs("main.c"))
        orig = fake.get
        fake.get = lambda gh, path, *a, **k: None if path.endswith("/readme") else orig(gh, path, *a, **k)
        repos, _ = run(fake)
        self.assertEqual(repos[0]["readme_html"], "")

    def test_a_file_that_is_gone_again_is_left_out(self):
        fake = Fake(blobs("README.md", "docs/a.md"))
        orig = fake.get
        fake.get = lambda gh, path, *a, **k: None if "/contents/" in path else orig(gh, path, *a, **k)
        repos, _ = run(fake)
        self.assertEqual(repos[0]["docs"], {})
        self.assertEqual(len(WARNINGS), 1)

    def test_a_repo_with_issues_switched_off_is_built(self):
        """GitHub answers 410 for its issue list"""
        fake = Fake(blobs("README.md"), repos=(dict(REPO, has_issues=False),))
        orig = fake.get

        def get(gh, path, *a, **k):
            if "/issues" in path:
                raise http_error(410)
            return orig(gh, path, *a, **k)
        fake.get = get
        repos, _ = run(fake)
        self.assertEqual(repos[0]["issues"], [])

    def test_a_draft_release_is_not_shown(self):
        """a build with the owner's own token gets drafts in the list"""
        rel = {"name": "", "published_at": None, "prerelease": False, "html_url": "https://github.com/o/a/releases/tag/x", "body_html": "", "assets": []}
        fake = Fake(blobs("README.md"))
        orig = fake.get
        fake.get = lambda gh, path, *a, **k: ([dict(rel, tag_name="v2", draft=True), dict(rel, tag_name="v1", draft=False)]
                                              if "/releases" in path and "page=1" in path else orig(gh, path, *a, **k))
        repos, _ = run(fake)
        self.assertEqual([x["tag"] for x in repos[0]["releases"]], ["v1"])
        self.assertEqual(repos[0]["release"], "v1")

    def test_an_empty_repo_list_fails(self):
        with self.assertRaises(RuntimeError):
            run(Fake(blobs(), repos=()))

    def test_many_api_calls_are_reported(self):
        with mock.patch.object(fetch, "CALL_WARN", 3):
            run(Fake(blobs("README.md")))
        self.assertTrue([w for w in WARNINGS if "API calls" in w], WARNINGS)


class Pages(unittest.TestCase):
    def pages(self, per_page_items, limit):
        gh = fetch.GitHub()
        WARNINGS.clear()
        with mock.patch.object(fetch.GitHub, "get", lambda self, path, accept=fetch.JSON, raw=False: [0] * per_page_items):
            return gh.pages("/repos/o/a/issues", limit=limit)

    def test_hitting_the_page_limit_warns(self):
        self.assertEqual(len(self.pages(100, 3)), 300)
        self.assertEqual(len(WARNINGS), 1)

    def test_a_short_last_page_is_quiet(self):
        self.assertEqual(len(self.pages(40, 3)), 40)
        self.assertEqual(WARNINGS, [])


if __name__ == "__main__":
    unittest.main()
