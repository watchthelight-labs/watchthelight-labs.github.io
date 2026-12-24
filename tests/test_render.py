# <wtl> project: watchthelight-labs.github.io | file: tests/test_render.py | author: watchthelight </wtl>
"""python -m unittest discover -s tests -t ."""
import datetime as dt
import re
import unittest
from pathlib import Path

from sitegen.links import Linker
from sitegen.render import Pages, ago, downloads, size, summary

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


class Ages(unittest.TestCase):
    """a page stands for hours after its build: an age in hours is wrong soon after"""
    def at(self, **back):
        return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**back)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def test_no_hours(self):
        self.assertIn(ago(self.at(minutes=1)), ("today", "1 d ago"))        # the second one just after midnight UTC
        self.assertIn(ago(self.at(hours=5)), ("today", "1 d ago"))
        self.assertEqual(ago(self.at(days=1)), "1 d ago")
        self.assertIn(ago(self.at(days=1, hours=5)), ("1 d ago", "2 d ago"))

    def test_longer(self):
        self.assertEqual([ago(self.at(days=n)) for n in (29, 30, 364, 365)], ["29 d ago", "1 mo ago", "12 mo ago", "1 y ago"])
        self.assertEqual(ago(None), "")


def repo(**kw):
    r = {"name": "R", "slug": "R", "url": "https://github.com/o/R", "description": "d", "language": "C", "license": "MIT",
         "stars": 0, "pushed": "2026-01-01T00:00:00Z", "release": "v1", "releases": [], "issues": [], "docs": ["README.md"]}
    r.update(kw)
    return r


class Tiles(unittest.TestCase):
    def test_release_badge_counts_pre_releases(self):
        """shields.io leaves pre-releases out unless asked: a repo with only those showed 'no releases'"""
        out = Pages(SITE, "b").tile(repo(release="v0.1-beta"))
        self.assertRegex(out, r"github/v/release/o/R\?[^\"]*include_prereleases")


class Docs(unittest.TestCase):
    docs = [f"d{n:02d}.md" for n in range(23)] + ["README.md"]

    def side(self, here):
        return Pages(SITE, "b").side(repo(docs=self.docs), here)

    def test_long_list_stays_closed_on_issue_and_release_pages(self):
        for here in ("#issues", "#releases", "README.md"):
            self.assertNotIn("side-docs\" open", self.side(here), here)

    def test_long_list_opens_on_one_of_its_docs(self):
        self.assertIn("side-docs\" open", self.side("d03.md"))

    def test_short_list_is_open(self):
        out = Pages(SITE, "b").side(repo(docs=["README.md", "a.md"]), "#issues")
        self.assertIn("side-docs\" open", out)


class DocTitles(unittest.TestCase):
    def title(self, path):
        out = Pages(SITE, "b").doc_page(repo(name="W"), path, "<p>x</p>")
        return out.split("<title>")[1].split("</title>")[0]

    def test_same_file_name_in_two_folders_differs(self):
        self.assertNotEqual(self.title("a/README.md"), self.title("b/README.md"))
        self.assertNotEqual(self.title("skills/x/SKILL.md"), self.title("skills/y/SKILL.md"))

    def test_top_level_file_keeps_its_name(self):
        self.assertEqual(self.title("CHANGELOG.md"), "CHANGELOG · W")

    def test_page_without_heading_gets_one(self):
        out = Pages(SITE, "b").doc_page(repo(), "a/LICENSE.md", "<p>x</p>")
        self.assertIn("<h1>a/LICENSE</h1>", out)
        out = Pages(SITE, "b").doc_page(repo(), "a/B.md", "<h1>Mine</h1><p>x</p>")
        self.assertEqual(out.count("<h1"), 1)


class Sizes(unittest.TestCase):
    def test_size(self):
        self.assertEqual([size(n) for n in (961, 2048, 3928517)], ["961 B", "2.0 KB", "3.7 MB"])

    def test_just_under_a_megabyte_is_not_1024_kb(self):
        for n in (1048526, 1048575):
            self.assertEqual(size(n), "1.0 MB", n)
        self.assertEqual(size(1048000), "1023.4 KB")

    def test_count(self):
        self.assertEqual(downloads(1), "1 download")
        self.assertEqual(downloads(9592), "9592 downloads")
        self.assertEqual(downloads(0), "0 downloads")


class Policy(unittest.TestCase):
    """the pages show text other people wrote: the browser is told to run our two script files and nothing else"""
    page = (Path(__file__).resolve().parents[1] / "src" / "page.html").read_text(encoding="utf-8")

    def rules(self):
        m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', self.page)
        self.assertIsNotNone(m)
        self.assertLess(m.start(), self.page.index("<link"))      # it only counts for what comes after it
        return dict((r.split(None, 1) + [""])[:2] for r in m.group(1).split("; "))

    def test_only_our_own_scripts_run(self):
        r = self.rules()
        self.assertEqual((r["default-src"], r["script-src"], r["base-uri"], r["form-action"]), ("'none'", "'self'", "'none'", "'none'"))

    def test_the_shell_itself_keeps_the_rules(self):
        self.assertEqual(re.findall(r"<script(?![^>]* src=\"/)", self.page), [])
        self.assertEqual(re.findall(r"\son\w+=", self.page), [])
        for host in re.findall(r'<link[^>]* href="(https://[^/"]+)[^"]*"[^>]* rel="stylesheet"', self.page):
            self.assertIn(host, self.rules()["style-src"])


class ThroughThePages(unittest.TestCase):
    """the helpers above must be the ones the pages use"""
    linker = Linker("o", {"R": {"slug": "R", "branch": "main", "docs": {"README.md"}, "issues": set()}})

    def test_release_page_shows_size_and_one_download(self):
        asset = {"name": "a.zip", "url": "https://example.test/a.zip", "size": 961, "downloads": 1}
        rel = {"tag": "v1", "name": "v1", "published": "2026-01-01T00:00:00Z", "prerelease": False, "body_html": "<p>x</p>",
               "assets": [asset]}
        out = Pages(SITE, "b").releases_page(repo(releases=[rel]), self.linker)
        self.assertIn("961 B · 1 download<", out)
        rel["body_html"] = "<h1>Big</h1><h2>Sub</h2>"
        out = Pages(SITE, "b").releases_page(repo(releases=[rel]), self.linker)
        self.assertEqual(out.count("<h1"), 1)
        self.assertIn("<h2>Big</h2><h3>Sub</h3>", out)
        self.assertNotIn("1 downloads", out)

    def test_issue_page_has_one_h1_when_the_body_starts_with_one(self):
        i = {"number": 1, "title": "T", "state": "open", "labels": [], "user": "u", "created": "2026-01-01T00:00:00Z",
             "url": "https://github.com/o/R/issues/1", "body_html": "<h1>Big</h1><h2>Sub</h2>",
             "comments": [{"user": "v", "created": "2026-01-01T00:00:00Z", "url": "https://github.com/o/R/issues/1#issuecomment-5",
                           "body_html": "<h1>Again</h1>"}]}
        out = Pages(SITE, "b").issue_page(repo(issues=[i]), i, self.linker)
        self.assertEqual(out.count("<h1"), 1)
        self.assertIn("<h2>Big</h2>", out)
        self.assertIn("<h3>Sub</h3>", out)


class CopyButton(unittest.TestCase):
    def test_the_button_is_hidden_until_the_script_shows_it(self):
        out = Pages(SITE, "b").side(repo(), "README.md")
        self.assertRegex(out, r"<button [^>]*\bhidden\b[^>]*data-copy=")
        js = (Path(__file__).resolve().parents[1] / "src" / "copy.js").read_text(encoding="utf-8")
        self.assertIn("b.hidden = false", js)

    def test_no_other_button_is_hidden(self):
        self.assertEqual(len(re.findall(r"<button\b", Pages(SITE, "b").side(repo(), "README.md"))), 1)


class Addresses(unittest.TestCase):
    """an address from GitHub goes into an attribute as text, like everything else"""
    BAD = 'https://x.test/"onmouseover="1'
    linker = ThroughThePages.linker

    def attrs(self, html):
        from html.parser import HTMLParser
        found = []
        p = HTMLParser()
        p.handle_starttag = lambda tag, attrs: found.append((tag, sorted(k for k, _ in attrs)))
        p.feed(html)
        return found

    def test_no_address_can_add_an_attribute(self):
        rel = {"tag": "v1", "name": "v1", "published": None, "prerelease": False, "body_html": "", "assets":
               [{"name": "a.zip", "url": self.BAD, "size": 1, "downloads": 0}]}
        i = {"number": 1, "title": "T", "state": "open", "labels": [], "user": "u", "created": None, "url": self.BAD, "body_html": "",
             "comments": [{"user": "v", "created": None, "url": 'https://x.test/#issuecomment-1"onmouseover="1', "body_html": ""}]}
        r = repo(url=self.BAD, releases=[rel], issues=[i])
        p = Pages(SITE, "b")
        for out in (p.releases_page(r, self.linker), p.issues_page(r), p.issue_page(r, i, self.linker), p.side(r, "README.md")):
            for tag, names in self.attrs(out):
                self.assertNotIn("onmouseover", names, out)

    def test_a_plain_address_is_unchanged(self):
        r = repo(url="https://github.com/o/R")
        self.assertIn('href="https://github.com/o/R" target="_blank"', Pages(SITE, "b").side(r, "README.md"))


class Summary(unittest.TestCase):
    def test_takes_the_first_paragraph_with_text_as_plain_text(self):
        body = '<p align="center"><img src="x.png" alt="logo"></p><p>Short.</p><p>The driver <b>reads</b> a &lt;table&gt; &amp; checks\nevery row of it.</p>'
        self.assertEqual(summary("R", body, "f"), "R: The driver reads a <table> & checks every row of it.")

    def test_cuts_a_long_one_at_a_word(self):
        got = summary("R", "<p>" + "several words here, " * 30 + "</p>", "f")
        self.assertLessEqual(len(got), 155)
        self.assertRegex(got, r"(several|words|here)\u2026$")

    def test_a_page_without_text_keeps_its_file_name(self):
        self.assertEqual(summary("R", "<pre>code</pre><p></p>", "R: LICENSE.md"), "R: LICENSE.md")

    def test_the_page_escapes_it(self):
        text = summary("R", '<p>&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt; and some more words to be long</p>', "f")
        head = Pages(SITE, "b").shell("/x/", "t", text, "").split("<body>")[0]
        self.assertNotIn("<script>alert(1)", head)
        self.assertNotIn('content="R: ">', head)


if __name__ == "__main__":
    unittest.main()
