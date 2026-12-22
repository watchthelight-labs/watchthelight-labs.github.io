# <wtl> project: watchthelight-labs.github.io | file: sitegen/fetch.py | author: watchthelight </wtl>
"""Everything the site shows, from the GitHub API: repos, READMEs and other markdown files already rendered to
HTML by GitHub (Accept: application/vnd.github.html+json), releases, issues and their comments.

With cache=True every response is kept in .cache/ (local runs only; CI always fetches fresh).
"""
import hashlib
import http.client
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .warn import warn

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
HTML = "application/vnd.github.html+json"
JSON = "application/vnd.github+json"
# a GITHUB_TOKEN in Actions may make 1,000 requests an hour; a full build is about 440 and grows with the repos
CALL_WARN = 800
# folders whose markdown is data, not pages (the research repo's 1,000 log files)
SKIP_MD = re.compile(r"^(logs/|node_modules/|vendor/|third_party/|\.github/)", re.I)


MAX_WAIT = 600     # seconds one rate limit may hold the build
TOTAL_WAIT = 900   # seconds all waits of a build may add up to; the job allows 20 minutes


def is_rate_limit(e):
    """True when GitHub refused a request because the hourly limit is used up (a 403 or 429 with no calls left, or a
    Retry-After). A plain 403, e.g. a file over 1 MB, is not a rate limit."""
    h = e.headers or {}
    return e.code in (403, 429) and bool(h.get("Retry-After") or h.get("x-ratelimit-remaining") == "0")


def is_too_large(e):
    """True when GitHub will not render a file because it is too large (over 1 MB): a 403 that is no rate limit, or the
    API's own "too_large" answer. Everything else (500, 502, 401, a 403 that talks of a rate limit) is a failure."""
    try:
        body = (e.read() or b"").decode("utf-8", "replace").lower()
    except Exception:   # noqa: BLE001  the body is only a second opinion
        body = ""
    if "too_large" in body or "too large" in body:
        return True
    return e.code == 403 and not is_rate_limit(e) and "rate limit" not in body


def rate_wait(e):
    """Seconds to wait for a rate limit (see is_rate_limit), else None, also when the wait is longer than MAX_WAIT."""
    if not is_rate_limit(e):
        return None
    h = e.headers or {}
    try:
        if h.get("Retry-After"):
            wait = int(h["Retry-After"])
        elif h.get("x-ratelimit-remaining") == "0":
            wait = int(h.get("x-ratelimit-reset", 0)) - int(time.time())
        else:
            return None
    except ValueError:
        return None
    wait = max(wait, 1) + 1
    return wait if wait <= MAX_WAIT else None


class GitHub:
    def __init__(self, cache=False):
        self.token = os.environ.get("GITHUB_TOKEN") or self._gh_token()
        self.cache = cache
        self.calls = 0
        self.waited = 0   # seconds spent waiting for rate limits

    @staticmethod
    def _gh_token():
        try:
            return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
        except Exception:   # noqa: BLE001  public data works without a token, just rate-limited
            return ""

    def get(self, path, accept=JSON, raw=False):
        url = path if path.startswith("http") else "https://api.github.com" + path
        key = CACHE / (hashlib.sha1(f"{accept}|{url}".encode()).hexdigest() + (".txt" if raw else ".json"))
        if self.cache and key.exists():
            text = key.read_text(encoding="utf-8")
            return text if raw else json.loads(text)
        req = urllib.request.Request(url, headers={"Accept": accept, "X-GitHub-Api-Version": "2022-11-28",
                                                   **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        self.calls += 1
        # A dropped connection or a 5xx from GitHub used to fail the whole build; try a few times first.
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    text = r.read().decode("utf-8")
                break
            except urllib.error.HTTPError as e:
                if e.code in (404, 409):
                    return None
                wait = rate_wait(e)
                if wait is not None and attempt < 3 and self.waited + wait <= TOTAL_WAIT:
                    warn(f"GitHub rate limit: waiting {wait} s")
                    self.waited += wait
                    time.sleep(wait)
                    continue
                if e.code < 500 or attempt == 3:
                    raise
            except (urllib.error.URLError, ConnectionError, TimeoutError, http.client.HTTPException):
                if attempt == 3:
                    raise
            time.sleep(5 * (attempt + 1))
        if self.cache:
            CACHE.mkdir(exist_ok=True)
            key.write_text(text, encoding="utf-8")
        return text if raw else json.loads(text)

    def need(self, path, accept=JSON):
        """get() for something that has to be there. A repo that is deleted, moved or made private while the build runs
        answers 404 from then on; read as "nothing", that would publish it half empty."""
        data = self.get(path, accept)
        if data is None:
            raise RuntimeError(f"GitHub has nothing at {path.split('?')[0]} any more; not publishing a half-empty site")
        return data

    def pages(self, path, accept=JSON, limit=10):
        out = []
        for page in range(1, limit + 1):
            sep = "&" if "?" in path else "?"
            data = self.need(f"{path}{sep}per_page=100&page={page}", accept)
            out += data
            if len(data) < 100:
                break
            if page == limit:
                warn(f"{path.split('?')[0]}: reached the limit of {limit * 100} items, there may be more")
        return out


def article(html: str) -> str:
    """GitHub wraps rendered files in <div id="file"><article class="markdown-body ...">; keep the inside."""
    m = re.search(r'<article[^>]*class="[^"]*markdown-body[^"]*"[^>]*>(.*)</article>', html or "", re.S)
    return (m.group(1) if m else (html or "")).strip()


def collect(org: str, skip, cache=False):
    """Every public, unarchived repo of the org except the names in skip."""
    gh = GitHub(cache)
    repos = []
    org_repos = gh.pages(f"/orgs/{org}/repos?type=public&sort=full_name")
    if not org_repos:
        raise RuntimeError(f"GitHub returned no repos for {org}; not building an empty site")
    for r in org_repos:
        name, branch = r["name"], r["default_branch"]
        if r["private"] or r["archived"] or name in skip:
            continue
        # drafts are in the list when the token belongs to somebody who can write to the repo (a local build)
        rel_list = [x for x in gh.pages(f"/repos/{org}/{name}/releases", HTML, 3) if not x.get("draft")]
        # with issues switched off the list answers 410
        issues = [i for i in gh.pages(f"/repos/{org}/{name}/issues?state=all", HTML, 5) if "pull_request" not in i] if r.get("has_issues", True) else []
        for i in issues:
            i["comment_list"] = gh.pages(f"/repos/{org}/{name}/issues/{i['number']}/comments", HTML, 3) if i["comments"] else []
        tree = gh.get(f"/repos/{org}/{name}/git/trees/{branch}?recursive=1")
        readme = gh.get(f"/repos/{org}/{name}/readme", HTML, raw=True)
        if readme is not None and (tree is None or tree.get("truncated")):
            # a repo with a README has files: a tree that is missing or cut would drop its docs and turn their links into GitHub links
            raise RuntimeError(f"{name}: GitHub gave no complete file tree for a repo that has a README; not publishing a half-empty site")
        if tree is None:
            warn(f"{name}: no file tree from GitHub, its docs are missing")
            tree = {"tree": []}
        elif tree.get("truncated"):
            warn(f"{name}: the file tree was truncated by GitHub, some docs are missing")
        md = sorted(t["path"] for t in tree["tree"] if t["type"] == "blob" and t["path"].lower().endswith(".md")
                    and not SKIP_MD.match(t["path"]))
        if readme is None and any(re.match(r"readme(\.\w+)?$", t["path"], re.I) for t in tree["tree"]):
            raise RuntimeError(f"GitHub no longer shows the README of {name}; not publishing a half-empty site")
        docs, stubbed = {}, []
        for p in md:
            if p.lower() == "readme.md":
                continue
            try:
                text = gh.get(f"/repos/{org}/{name}/contents/{urllib.parse.quote(p)}?ref={branch}", HTML, raw=True)
                if text is None:
                    warn(f"{name}/{p}: gone since the file list was read; left out")
                    continue
                docs[p] = article(text)
            except urllib.error.HTTPError as e:   # a file over 1 MB: this page only links to GitHub
                if not is_too_large(e):   # a rate limit, a 5xx that outlived its retries, a 401: fail the build, do not publish a stub site
                    raise
                warn(f"{name}/{p}: GitHub answered {e.code}; the page links to GitHub instead")
                docs[p] = (f'<p>This file can\'t be shown here. <a class="ext" target="_blank" rel="noopener" '
                           f'href="https://github.com/{org}/{name}/blob/{branch}/{urllib.parse.quote(p)}">Read it on GitHub</a>.</p>')
                stubbed.append(p)
        repos.append({
            "name": name, "branch": branch, "url": r["html_url"], "description": r.get("description") or "",
            "language": r.get("language"), "license": (r.get("license") or {}).get("spdx_id"),
            "stars": r.get("stargazers_count", 0), "pushed": r.get("pushed_at"), "topics": r.get("topics", []),
            "homepage": r.get("homepage"),
            "release": rel_list[0]["tag_name"] if rel_list else None,
            "releases": [{"tag": x["tag_name"], "name": x.get("name") or x["tag_name"], "published": x.get("published_at"),
                          "prerelease": x.get("prerelease"), "url": x["html_url"], "body_html": x.get("body_html") or "",
                          "assets": [{"name": a["name"], "size": a["size"], "url": a["browser_download_url"],
                                      "downloads": a.get("download_count", 0)} for a in x.get("assets", [])]}
                         for x in rel_list],
            "issues": [{"number": i["number"], "title": i["title"], "state": i["state"], "url": i["html_url"],
                        "user": (i.get("user") or {}).get("login", "ghost"), "created": i["created_at"], "updated": i["updated_at"],
                        "closed": i.get("closed_at"), "labels": [l["name"] for l in i.get("labels", [])],
                        "body_html": i.get("body_html") or "",
                        "comments": [{"user": (c.get("user") or {}).get("login", "ghost"), "created": c["created_at"], "url": c["html_url"],
                                      "body_html": c.get("body_html") or ""} for c in i["comment_list"]]}
                       for i in issues],
            "readme_html": article(readme), "docs": docs, "stubbed": stubbed,
        })
    if gh.calls > CALL_WARN:
        warn(f"{gh.calls} GitHub API calls in one build; a token allows about 1,000 an hour")
    return repos, gh.calls
