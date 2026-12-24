# <wtl> project: watchthelight-labs.github.io | file: tests/test_links.py | author: watchthelight </wtl>
import unittest

from sitegen.links import Linker, demote, md_page

REPOS = {"r": {"slug": "r", "branch": "main", "docs": {"docs/X.md", "docs/a b.md"}, "issues": {3}, "releases": True},
         "bare": {"slug": "bare", "branch": "main", "docs": set(), "issues": set(), "releases": False}}


class Rewrite(unittest.TestCase):
    def setUp(self):
        self.l = Linker("o", REPOS)

    def test_code_samples_are_left_alone(self):
        for sample in ('<pre>href="docs/X.md"</pre>', '<pre><code>&lt;a href="docs/X.md"&gt;</code></pre>',
                       '<p>src="a.png" and href="https://github.com/o/r/issues/3"</p>'):
            self.assertEqual(self.l.rewrite(sample, "r"), sample)

    def test_real_attributes_are_rewritten(self):
        out = self.l.rewrite('<p><a href="docs/X.md">x</a> <img src="a.png"> <a href="https://github.com/o/r/issues/3">i</a></p>', "r")
        self.assertIn('href="/r/docs/X/"', out)
        self.assertIn('src="https://raw.githubusercontent.com/o/r/main/a.png"', out)
        self.assertIn('href="/r/issues/3/"', out)

    def test_data_attributes_are_not_touched(self):
        s = '<img src="https://camo.example/x" data-canonical-src="a.png">'
        self.assertEqual(self.l.rewrite(s, "r"), s)

    def test_signed_picture_links_become_lasting_ones(self):
        """the API signs these for five minutes; a page lives for six hours or longer"""
        u = "15576cc9-e388-4084-a3f8-0123456789ab"
        signed = f"https://private-user-images.githubusercontent.com/80904010/687360982-{u}.png?jwt=aaa.bbb.ccc"
        out = self.l.rewrite(f'<a href="{signed}"><img src="{signed}" alt="x"></a><video src="{signed.replace(".png", ".mp4")}"></video>', "r")
        self.assertNotIn("jwt=", out)
        self.assertNotIn("private-user-images", out)
        self.assertEqual(out.count(f"https://github.com/user-attachments/assets/{u}\""), 3)

    def test_other_signed_links_stay(self):
        s = '<img src="https://private-user-images.githubusercontent.com/1/no-uuid-here.png?jwt=x">'
        self.assertEqual(self.l.rewrite(s, "r"), s)

    def test_anchors_lose_the_prefix_but_text_and_the_page_s_own_ids_stay(self):
        out = self.l.rewrite('<h2>T</h2><a id="user-content-t" name="user-content-t" class="anchor" href="#t"></a>', "r")
        self.assertIn('<a id="t" name="t" class="anchor" href="#t">', out)
        sample = '<pre><code>id="user-content-t"</code></pre>'
        self.assertEqual(self.l.rewrite(sample, "r"), sample)
        for own in ("main", "stars", "issuecomment-12"):      # a comment must not take over an id of the page around it
            s = f'<a id="user-content-{own}"></a>'
            self.assertEqual(self.l.rewrite(s, "r"), s)

    def test_only_pages_that_are_built_are_linked(self):
        """a link nobody built a page for stays a GitHub link: the link check must not fail because of somebody's comment"""
        gh = "https://github.com/o/"
        for url in ("bare/issues", "bare/issues/new", "bare/releases", "bare/releases/tag/v1", "r/issues/4", "r/issues/01", "r/issues/0",
                    "r/issues/%EF%BC%91", "r/issues/\u0663", "r/blob/main/docs/none.md", "nothere/issues/3"):
            out = self.l.rewrite(f'<a href="{gh}{url}">x</a>', "r")
            self.assertIn(f'href="{gh}{url}"', out, url)
            self.assertIn("ext", out, url)

    def test_pages_that_are_built_are_still_linked(self):
        gh = "https://github.com/o/"
        for url, want in (("r/issues", "/r/issues/"), ("r/issues/new", "/r/issues/"), ("r/issues/3", "/r/issues/3/"),
                          ("r/releases", "/r/releases/"), ("r/releases/tag/v1", "/r/releases/#v1"), ("bare", "/bare/")):
            out = self.l.rewrite(f'<a href="{gh}{url}">x</a>', "r")
            self.assertIn(f'href="{want}"', out, url)

    def test_srcset_follows_the_rules_of_src(self):
        """a dark and a light logo in <picture> live in srcset; a relative one would 404 on the site"""
        raw = "https://raw.githubusercontent.com/o/r/main/"
        out = self.l.rewrite('<picture><source media="(prefers-color-scheme: dark)" srcset="img/dark.png"><img src="img/l.png"></picture>', "r")
        self.assertIn(f'srcset="{raw}img/dark.png"', out)
        out = self.l.rewrite('<source srcset="a.png 1x, https://example.org/b.png 2x,c%20d.png">', "r")
        self.assertIn(f'srcset="{raw}a.png 1x, https://example.org/b.png 2x, {raw}c%20d.png"', out)
        u = "15576cc9-e388-4084-a3f8-0123456789ab"
        out = self.l.rewrite(f'<source srcset="https://private-user-images.githubusercontent.com/1/2-{u}.png?jwt=a.b.c">', "r")
        self.assertIn(f'srcset="https://github.com/user-attachments/assets/{u}"', out)

    def test_srcset_in_text_and_data_addresses_stay(self):
        for s in ('<p>srcset="a.png"</p>', '<img data-srcset="a.png">', '<source srcset="data:image/png;base64,AAAA 1x">',
                  '<source srcset="https://example.org/a.png">'):
            self.assertEqual(self.l.rewrite(s, "r"), s)

    def test_md_page_quotes(self):
        self.assertEqual(md_page("r", "docs/a b.md"), "/r/docs/a%20b/")


class OldNames(unittest.TestCase):
    def setUp(self):
        self.l = Linker("o", {"New": {"slug": "New", "branch": "main", "docs": {"README.md"}, "issues": {3}, "releases": True}},
                        {"Old": "New"})

    def link(self, url):
        return self.l.rewrite(f'<a href="https://github.com/o/{url}">x</a>', "New")

    def test_a_renamed_repo_s_links_stay_on_the_site(self):
        self.assertIn('href="/New/"', self.link("Old"))
        self.assertIn('href="/New/"', self.link("Old#readme"))
        self.assertIn('href="/New/issues/3/#issuecomment-9"', self.link("Old/issues/3#issuecomment-9"))
        self.assertIn('href="/New/releases/#v1"', self.link("Old/releases/tag/v1"))
        self.assertIn('href="/New/releases/"', self.link("Old/releases/tag/0.12.1%EF%BC%89"))   # a full-width bracket after the address

    def test_what_the_site_has_no_page_for_still_leaves(self):
        for url in ("Old/commit/abc", "Old/issues/4", "Merged/issues/3"):
            self.assertIn(f'href="https://github.com/o/{url}"', self.link(url))


class Demote(unittest.TestCase):
    """the page has its own h1; a heading level 1 in an issue or comment goes down one level"""
    def test_h1_in_a_body_becomes_h2_and_the_rest_follows(self):
        out = demote('<div class="markdown-heading"><h1 dir="auto">A</h1></div><h2>B</h2><h3>C</h3>')
        self.assertEqual(out, '<div class="markdown-heading"><h2 dir="auto">A</h2></div><h3>B</h3><h4>C</h4>')

    def test_body_that_starts_below_h1_is_untouched(self):
        sample = "<h3>Machine</h3><p>x</p><h4>y</h4>"
        self.assertEqual(demote(sample), sample)

    def test_code_and_text_that_look_like_headings_are_untouched(self):
        sample = "<h1>x</h1><pre>&lt;h1&gt;</pre><p>h1</p><hr>"
        self.assertEqual(demote(sample), "<h2>x</h2><pre>&lt;h1&gt;</pre><p>h1</p><hr>")

    def test_level_stops_at_six(self):
        self.assertEqual(demote("<h1>a</h1><h6>b</h6>"), "<h2>a</h2><h6>b</h6>")


if __name__ == "__main__":
    unittest.main()
