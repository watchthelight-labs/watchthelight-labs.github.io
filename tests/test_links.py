# <wtl> project: watchthelight-labs.github.io | file: tests/test_links.py | author: watchthelight </wtl>
import unittest

from sitegen.links import Linker, md_page

REPOS = {"r": {"slug": "r", "branch": "main", "docs": {"docs/X.md", "docs/a b.md"}, "issues": {3}}}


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

    def test_md_page_quotes(self):
        self.assertEqual(md_page("r", "docs/a b.md"), "/r/docs/a%20b/")


if __name__ == "__main__":
    unittest.main()
