# <wtl> project: watchthelight-labs.github.io | file: tests/test_build.py | author: watchthelight </wtl>
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
