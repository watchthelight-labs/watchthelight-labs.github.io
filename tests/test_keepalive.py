# <wtl> project: watchthelight-labs.github.io | file: tests/test_keepalive.py | author: watchthelight </wtl>
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "keepalive.py"


def repo_with_commit_aged(days):
    tmp = tempfile.mkdtemp()
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - days * 86400)) + "+0000"
    env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x.test",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x.test")
    subprocess.run(["git", "init", "-q", tmp], check=True)
    subprocess.run(["git", "-C", tmp, "commit", "--allow-empty", "-q", "-m", "old"], check=True, env=env)
    return tmp


def count(tmp):
    return int(subprocess.run(["git", "-C", tmp, "rev-list", "--count", "HEAD"], capture_output=True, text=True, check=True).stdout)


def run(tmp, *args):
    return subprocess.run([sys.executable, str(TOOL), "--no-push", *args], cwd=tmp, capture_output=True, text=True)


class Keepalive(unittest.TestCase):
    def test_an_old_repo_gets_one_commit(self):
        tmp = repo_with_commit_aged(50)
        r = run(tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(count(tmp), 2)
        self.assertEqual(run(tmp).returncode, 0)      # now fresh: no second commit
        self.assertEqual(count(tmp), 2)

    def test_a_recent_commit_is_left_alone(self):
        tmp = repo_with_commit_aged(5)
        self.assertEqual(run(tmp).returncode, 0)
        self.assertEqual(count(tmp), 1)

    def test_days_can_be_changed(self):
        tmp = repo_with_commit_aged(5)
        run(tmp, "--days", "3")
        self.assertEqual(count(tmp), 2)


if __name__ == "__main__":
    unittest.main()
