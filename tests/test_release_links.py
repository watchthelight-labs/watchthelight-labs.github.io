# <wtl> project: watchthelight-labs.github.io | file: tests/test_release_links.py | author: watchthelight </wtl>
import unittest
from html.parser import HTMLParser

from sitegen.links import Linker

REPOS = {"r": {"slug": "r", "branch": "main", "docs": set(), "issues": set(), "releases": True}}


def tags(html):
    """[(tag, {attribute: value})] the way a browser reads them"""
    out = []
    p = HTMLParser()
    p.handle_starttag = lambda tag, attrs: out.append((tag, dict(attrs)))
    p.feed(html)
    return out


class ReleaseLinks(unittest.TestCase):
    def setUp(self):
        self.l = Linker("o", REPOS)

    def test_a_release_link_stays_one_attribute(self):
        """the tag comes from the address, percent-encoded; whatever it holds has to stay inside href"""
        for tag in ("v1%22%20onmouseover=%22x", "v1%22%3E%3Cimg%20src=x%20onerror=x%3E", "v1%26quot;%20x=%26quot;", "v1'%20x='", "v1%3Cb%3E"):
            out = self.l.rewrite(f'<a href="https://github.com/o/r/releases/tag/{tag}">a</a>', "r")
            found = tags(out)
            self.assertEqual([(t, sorted(a)) for t, a in found], [("a", ["href"])], out)
            self.assertTrue(found[0][1]["href"].startswith("/r/releases/#v1"), out)

    def test_a_release_link_still_finds_its_section(self):
        for tag, want in (("v0.15.6", "#v0.15.6"), ("nvgfx-2.6.2%2B1", "#nvgfx-2.6.2%2B1"), ("a%20b", "#a%20b")):
            out = self.l.rewrite(f'<a href="https://github.com/o/r/releases/tag/{tag}">a</a>', "r")
            self.assertEqual(tags(out)[0][1]["href"], "/r/releases/" + want)


if __name__ == "__main__":
    unittest.main()
