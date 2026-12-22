# <wtl> project: watchthelight-labs.github.io | file: tests/test_hostile.py | author: watchthelight </wtl>
"""Text from GitHub is text. The whole site is built twice against a made-up GitHub, once with harmless values and once with
a hostile string in every field of the fetched objects that the pages show (not in the bodies GitHub renders); every written
page is parsed, and its elements and attributes must be the same in both."""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import build
from sitegen import fetch
from sitegen.warn import WARNINGS
from tests import test_end_to_end as fake

ROOT = Path(__file__).resolve().parents[1]
HOSTILE = '"><x onmouseover=1>\'><script>alert(1)</script><img src=x onerror=alert(2)>&quot;{{BODY}}'
PLAIN = "plain"


class Shape(HTMLParser):
    """every start tag with the names of its attributes, and every end tag, in order"""
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, tuple(sorted(k for k, _ in attrs))))

    def handle_endtag(self, tag):
        self.found.append(("/" + tag, ()))


def answers(value):
    """the made-up GitHub of the end to end test, with `value` in every field a page shows"""
    a = copy.deepcopy(fake.ANSWERS)
    org = f"/orgs/{fake.ORG}/repos"
    norm = next(r for r in a[org] if r["name"] == "Norm")
    norm.update(description=value, language=value, license={"spdx_id": value})
    rel = f"/repos/{fake.ORG}/Norm/releases"
    a[rel] = [fake.release(f"t{value}", name=value)]
    a[rel][0]["assets"][0]["name"] = value
    iss = f"/repos/{fake.ORG}/Norm/issues"
    a[iss] = [fake.issue(1, comments=1, title=value, user={"login": value}, labels=[{"name": value}]), fake.issue(3, state="closed", title=value)]
    a[iss + "/1/comments"][0]["user"] = {"login": value}
    return a


def built(value):
    """(directory of the finished site, its temporary folder)"""
    tmp = tempfile.TemporaryDirectory()
    dist = Path(tmp.name) / "dist"
    site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
    site.update(hidden=["Shy", "watchthelight-labs.github.io"], renamed={}, merged=[])
    site["featured"]["next"] = "Next: {release:Norm}"   # the latest release tag of a repo that the fake holds, on the home page
    (Path(tmp.name) / "site.json").write_text(json.dumps(site), encoding="utf-8")
    WARNINGS.clear()
    out = io.StringIO()
    with mock.patch.object(fake, "ANSWERS", answers(value)), mock.patch.object(fetch.GitHub, "get", fake.get), \
            mock.patch.object(fetch.GitHub, "_gh_token", return_value=""), mock.patch.object(build, "ROOT", Path(tmp.name)), \
            mock.patch.object(build, "DIST", dist), mock.patch.object(sys, "argv", ["build.py"]), \
            mock.patch.dict(os.environ, {"WTL_PRIVATE_NAMES": "secret-one"}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        build.main()
    return dist, tmp


def shapes(dist):
    out = {}
    for f in sorted(dist.rglob("*.html")):
        p = Shape()
        p.feed(f.read_text(encoding="utf-8"))
        p.close()
        out[f.relative_to(dist).as_posix()] = p.found
    return out


class Hostile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plain, t1 = built(PLAIN)
        hostile, t2 = built(HOSTILE)
        cls.plain, cls.hostile, cls.tmps = plain, hostile, (t1, t2)
        cls.a, cls.b = shapes(plain), shapes(hostile)

    @classmethod
    def tearDownClass(cls):
        for t in cls.tmps:
            t.cleanup()

    def test_the_same_pages_are_written(self):
        self.assertEqual(sorted(self.a), sorted(self.b))
        self.assertGreater(len(self.a), 5)

    def test_every_page_has_the_same_elements_and_attributes(self):
        for page in self.a:
            self.assertEqual(self.a[page], self.b[page], page)

    def test_the_string_is_on_the_pages_as_text(self):
        """the check above would also pass if the values never got there"""
        seen = "".join(f.read_text(encoding="utf-8") for f in self.hostile.rglob("*.html"))
        self.assertIn("&quot;&gt;&lt;x onmouseover=1&gt;", seen)
        for where in ("Norm/index.html", "Norm/releases/index.html", "Norm/issues/index.html", "Norm/issues/1/index.html", "index.html"):
            text = (self.hostile / where).read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;alert(1)", text, where)

    def test_no_page_has_a_script_or_a_handler_the_harmless_build_lacks(self):
        for page, found in self.b.items():
            names = [n for _, attrs in found for n in attrs]
            self.assertFalse([n for n in names if n.startswith("on")], page)
            self.assertEqual([t for t, _ in found].count("script"), [t for t, _ in self.a[page]].count("script"), page)

    def test_the_other_files_hold_the_string_as_data(self):
        rows = json.loads((self.hostile / "repos.json").read_text(encoding="utf-8"))
        self.assertEqual(rows[0]["description"], HOSTILE)
        self.assertNotIn("<x", (self.hostile / "sitemap.xml").read_text(encoding="utf-8"))

    def test_the_link_checker_still_accepts_the_site(self):
        import subprocess
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_links.py"), str(self.hostile)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
