# <wtl> project: watchthelight-labs.github.io | file: tests/test_guard.py | author: watchthelight </wtl>
import tempfile
import unittest
from pathlib import Path

from sitegen.guard import leaks, names_from_env


class Leaks(unittest.TestCase):
    def test_lists_pages_and_counts_but_never_the_name(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a").mkdir()
            (root / "a" / "index.html").write_text("<p>see Secret-Repo and secret-repo</p>", encoding="utf-8")
            (root / "index.html").write_text("<p>clean</p>", encoding="utf-8")
            (root / "x.png").write_bytes(b"Secret-Repo")
            (root / "repos.json").write_text('[{"description": "goes with Secret-Repo"}]', encoding="utf-8")
            found = leaks(root, ["SECRET-repo"])
        self.assertEqual(found, [("a/index.html", 2), ("repos.json", 1)])

    def test_nothing_configured_nothing_found(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "index.html").write_text("anything", encoding="utf-8")
            self.assertEqual(leaks(Path(d), []), [])

    def test_names_from_the_environment(self):
        self.assertEqual(names_from_env({"WTL_PRIVATE_NAMES": " a , b,,"}), ["a", "b"])
        self.assertEqual(names_from_env({}), [])
