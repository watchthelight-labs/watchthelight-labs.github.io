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


def http_error(code, **headers):
    h = email.message.Message()
    for k, v in headers.items():
        h[k.replace("_", "-")] = str(v)
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(b"{}"))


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

    def test_a_cut_off_file_tree_is_reported(self):
        run(Fake({"tree": [], "truncated": True}))
        self.assertTrue([w for w in WARNINGS if "truncated" in w or "cut off" in w], WARNINGS)

    def test_a_missing_file_tree_is_reported(self):
        run(Fake(None))
        self.assertEqual(len(WARNINGS), 1)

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
