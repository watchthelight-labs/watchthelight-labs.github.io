# <wtl> project: watchthelight-labs.github.io | file: tests/test_guard.py | author: watchthelight </wtl>
import tempfile
import unittest
from pathlib import Path

from sitegen.guard import env_warning, leaks, names_from_env


def scan(files, names):
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            f = Path(d) / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return leaks(Path(d), names)


class Leaks(unittest.TestCase):
    def test_lists_pages_and_counts_but_never_the_name(self):
        found = scan({"a/index.html": "<p>see Secret-Repo and secret-repo</p>", "index.html": "<p>clean</p>", "x.png": b"Secret-Repo",
                      "repos.json": '[{"description": "goes with Secret-Repo"}]'}, ["SECRET-repo"])
        self.assertEqual(found, [("a/index.html", 1, 2), ("repos.json", 1, 1)])

    def test_the_number_is_the_place_in_the_list(self):
        found = scan({"p.html": "one-name and Two-Name and two-name"}, ["one-name", "two-name", "absent"])
        self.assertEqual(found, [("p.html", 1, 1), ("p.html", 2, 2)])

    def test_nothing_configured_nothing_found(self):
        self.assertEqual(scan({"index.html": "anything"}, []), [])

    def test_every_way_of_writing_a_name_is_found(self):
        """a name that is still read as the name by a person or a browser: entities, percent-encoding, markup in the middle,
        zero-width characters, other hyphens"""
        for text in ('<a href="https://github.com/o/%53ecret-One">x</a>', "Secret<span></span>-One", "Secret&#45;One", "Secret\u200b-One",
                     "Secret\u2011One", "S&#101;cret-One", "<img alt='S&#x65;cret-One'>", "SECRET\u2212ONE", "Secret&amp;#45;One",
                     "<b>Sec</b><i>ret</i>-One", "Secret%252DOne", "Sec\u00adret-One", "\uff33ecret-One"):
            self.assertEqual([k for _, k, _ in scan({"p.html": text}, ["secret-one"])], [1], text)

    def test_every_file_that_is_written_is_read(self):
        for name in ("CNAME", "logo.svg", "robots.txt", "sitemap.xml", "style.css", "a/index.html", "repos.json"):
            self.assertEqual(len(scan({name: "x secret-one y"}, ["secret-one"])), 1, name)

    def test_json_escapes_are_read(self):
        self.assertEqual(len(scan({"repos.json": '{"n": "secret\\u2011one"}'}, ["secret-one"])), 1)

    def test_text_that_is_not_the_name_is_quiet(self):
        for text in ("secret one", "secretone", "secret-on", "secret and one", "<b>secret</b> <i>one</i>", "secret.one", "%53ecret", "s e c r e t - o n e"):
            self.assertEqual(scan({"p.html": text}, ["secret-one"]), [], text)

    def test_a_name_in_an_address_is_hidden_in_the_report(self):
        found = scan({"Norm/docs/Secret-One/index.html": "<p>x</p>", "Norm/docs/Secret\u2011One-2/index.html": "x"}, ["secret-one"])
        self.assertEqual(sorted((p, k) for p, k, _ in found), [("Norm/docs/***-2/index.html", 1), ("Norm/docs/***/index.html", 1)])
        for p, k, n in found:
            self.assertNotIn("secret", p.lower())

    def test_a_name_that_reads_through_the_hiding_hides_the_whole_address(self):
        found = scan({"Sec\u200bret-One/index.html": "x"}, ["secret-one"])
        self.assertEqual(found, [("(address hidden)", 1, 1)])

    def test_a_name_made_of_nothing_visible_matches_nothing(self):
        self.assertEqual(scan({"p.html": "text"}, ["\u200b"]), [])


class Environment(unittest.TestCase):
    def test_names_from_the_environment(self):
        self.assertEqual(names_from_env({"WTL_PRIVATE_NAMES": " a , b,,"}), ["a", "b"])
        self.assertEqual(names_from_env({}), [])

    def test_an_empty_list_in_ci_is_said_once(self):
        for env in ({"GITHUB_ACTIONS": "true"}, {"GITHUB_ACTIONS": "true", "WTL_PRIVATE_NAMES": " , "}):
            self.assertIn("OFF", env_warning(env))

    def test_a_pull_request_is_quiet(self):
        """its job has no secret by design, so the empty list is expected there"""
        self.assertIsNone(env_warning({"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "pull_request"}))
        self.assertIn("OFF", env_warning({"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "schedule"}))

    def test_a_list_or_a_local_run_is_quiet(self):
        self.assertIsNone(env_warning({"GITHUB_ACTIONS": "true", "WTL_PRIVATE_NAMES": "a"}))
        self.assertIsNone(env_warning({}))
        self.assertIsNone(env_warning({"GITHUB_ACTIONS": "false"}))
