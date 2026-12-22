# <wtl> project: watchthelight-labs.github.io | file: tests/test_site_json.py | author: watchthelight </wtl>
import json
import re
import unittest
from pathlib import Path

from sitegen.render import Pages

SITE = json.loads((Path(__file__).resolve().parents[1] / "site.json").read_text(encoding="utf-8"))


def repo(name, release):
    return {"name": name, "slug": name, "release": release, "license": None, "language": None, "stars": 0, "releases": [],
            "issues": [], "description": "d", "pushed": None, "url": "u", "hidden": False}


class Facts(unittest.TestCase):
    def test_the_macos_number_is_the_same_everywhere(self):
        self.assertIn(SITE["macos"], SITE["featured"]["os"])

    def test_the_macos_chip_says_when_it_was_tested(self):
        # a hardware status that carries no date reads as "works today"
        self.assertRegex(SITE["featured"]["os"], r"\b20\d\d-\d\d(-\d\d)?\b")

    def test_the_macos_chip_names_the_developer_beta(self):
        # the public OpenCore README says the machine runs the developer beta since that date
        self.assertIn("developer beta", SITE["featured"]["os"])

    def test_the_latest_release_is_not_in_a_sentence_about_a_test(self):
        # a later release that was not tested on that macOS must not read as tested on it
        for sentence in re.split(r"(?<=\.) ", SITE["featured"]["next"]):
            self.assertFalse("{release:" in sentence and "tested" in sentence, sentence)

    def test_the_status_text_ends_in_a_full_stop(self):
        self.assertTrue(SITE["featured"]["next"].endswith("."))

    def test_a_release_number_is_not_typed_in(self):
        # a version written by hand goes stale; {release:Repo} is filled from the repo's latest release
        self.assertIsNone(re.search(r"\b\d+\.\d+\.\d+\b", re.sub(r"26\.\d+\.\d+", "", SITE["featured"]["next"])),
                          SITE["featured"]["next"])

    def test_release_placeholder_is_filled_from_the_latest_release(self):
        site = dict(SITE, featured=dict(SITE["featured"], next="Wi-Fi {release:WTLWireless} works."))
        out = Pages(site, "now").home([repo("WTLWireless", "0.15.5")])
        self.assertIn("Wi-Fi 0.15.5 works.", out)
        self.assertNotIn("{release:", out)

    def test_a_missing_release_does_not_leave_the_placeholder(self):
        site = dict(SITE, featured=dict(SITE["featured"], next="Wi-Fi {release:Gone} works."))
        out = Pages(site, "now").home([repo("WTLWireless", None)])
        self.assertNotIn("{release:", out)

    def test_plain_text_is_unchanged(self):
        site = dict(SITE, featured=dict(SITE["featured"], next="Nothing to fill."))
        self.assertIn("Nothing to fill.", Pages(site, "now").home([]))


if __name__ == "__main__":
    unittest.main()
