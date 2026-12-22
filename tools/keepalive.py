#!/usr/bin/env python3
# <wtl> project: watchthelight-labs.github.io | file: tools/keepalive.py | author: watchthelight </wtl>
"""Keep this repo's scheduled workflows enabled.

GitHub turns off scheduled workflows of a public repo after 60 days without repository activity. When the newest
commit is older than --days (default 30), this adds one empty commit and pushes it. It needs only the job's own
GITHUB_TOKEN with contents: write, no extra token. Run from a checkout.

  python tools/keepalive.py [--days 30] [--no-push]
"""
import argparse
import subprocess
import sys
import time


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    age = (time.time() - int(git("log", "-1", "--format=%ct"))) / 86400
    if age <= a.days:
        print(f"newest commit is {age:.0f} days old: nothing to do")
        return
    git("-c", "user.name=watchthelight", "-c", "user.email=admin@watchthelight.org", "commit", "--allow-empty", "-q",
        "-m", "keepalive: the newest commit was %d days old" % age)
    print(f"newest commit was {age:.0f} days old: added an empty commit")
    if not a.no_push:
        git("push")


if __name__ == "__main__":
    sys.exit(main())
