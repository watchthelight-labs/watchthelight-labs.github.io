# <wtl> project: watchthelight-labs.github.io | file: sitegen/links.py | author: watchthelight </wtl>
"""Rewrite the links in GitHub-rendered HTML so our own content stays on the site.

- github.com/<org>/<repo>, its .md files, issues, releases  -> the matching site page
- relative .md links                                         -> the site page of that file
- relative images                                            -> raw.githubusercontent.com (so they show)
- pictures attached to issues                                -> their lasting address (the API's signed one dies in 5 minutes)
- other files of ours (code, plists)                         -> GitHub's file view, marked as leaving the site
- everything else (third-party sites)                        -> unchanged, opens in a new tab, marked as leaving
"""
import posixpath
import re
import urllib.parse
from html import unescape

ATTR = re.compile(r'(?<![\w-])(href|src)="([^"]*)"')   # not data-src and the like
SRCSET = re.compile(r'(?<![\w-])srcset="([^"]*)"')   # a list of "address 2x" candidates, each with the rules of src
TAG = re.compile(r"<[a-zA-Z][^>]*>")                  # attributes count inside tags only, not in code samples
OWN_ID = re.compile(r'(?<![\w-])(id|name)="user-content-(?!(?:main|stars|issuecomment-\d+)")')   # the page's own ids stay its own
SIGNED = re.compile(r"^https://private-user-images\.githubusercontent\.com/\d+/\d+-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.\w+")


HEADING = re.compile(r"<(/?)h([1-6])\b")


def demote(html: str) -> str:
    """The page has its own h1. A body (issue, comment) that uses level 1 goes down one level, the rest with it."""
    if not re.search(r"<h1\b", html):
        return html
    return HEADING.sub(lambda m: f"<{m.group(1)}h{min(int(m.group(2)) + 1, 6)}", html)


def md_page(repo: str, path: str) -> str:
    """Site URL of a markdown file: docs/X.md -> /repo/docs/X/, dir/README.md -> /repo/dir/, README.md -> /repo/"""
    p = path[:-3] if path.lower().endswith(".md") else path
    base = posixpath.basename(p)
    if base.lower() == "readme":
        p = posixpath.dirname(p)
    return f"/{repo}/" + (urllib.parse.quote(p) + "/" if p else "")


class Linker:
    def __init__(self, org: str, repos: dict, renamed: dict = None):
        """repos: name -> {"slug" (URL folder), "branch", "docs": set of md paths, "issues": set of numbers,
        "releases": True when the repo has a releases page}. A link becomes a site link only when that page is built.
        renamed: old name -> new name, only for repos that kept their issues and releases (not for merged ones)."""
        self.org, self.repos, self.renamed = org, repos, renamed or {}
        self.gh = re.compile(rf"^https?://github\.com/{re.escape(org)}/([^/?#]+)(/[^?#]*)?(\?[^#]*)?(#.*)?$", re.I)

    def _ours(self, repo, rest, anchor):
        """A github.com/<org>/<repo>/... URL -> site path, or None if the site has no page for it."""
        info, old = self.repos.get(repo), False
        if not info:
            info, old = self.repos.get(self.renamed.get(repo)), True
        if not info:
            return None
        rest = (rest or "").rstrip("/")
        anchor = anchor or ""
        # a heading anchor in an old text may be gone from today's page; comment anchors stay with their issue
        if old and not rest.startswith("/issues/"):
            anchor = ""
        s = info["slug"]
        if rest == "":
            return f"/{s}/{anchor}"
        m = re.match(r"^/(?:blob|tree)/[^/]+/(.+)$", rest)
        if m:
            path = urllib.parse.unquote(m.group(1))
            if path.lower().endswith(".md") and (path in info["docs"] or path.lower() == "readme.md"):
                return md_page(s, path) + anchor
            return None
        m = re.match(r"^/issues/([1-9][0-9]*)$", rest, re.A)   # "01" is not the page of issue 1
        if m and int(m.group(1)) in info["issues"]:
            return f"/{s}/issues/{m.group(1)}/{anchor}"
        if rest in ("/issues", "/issues/new") and info["issues"]:
            return f"/{s}/issues/"
        m = re.match(r"^/releases(?:/tag/(.+))?$", rest)
        if m and info.get("releases"):
            # the tag is text from somebody's link: decoded and quoted again, so that no quote or bracket in it is live
            tag = urllib.parse.unquote(unescape(m.group(1) or ""))
            if old and not re.fullmatch(r"[\w.+-]+", tag, re.A):   # GitHub takes a bracket after a bare address into the link
                tag = ""
            return f"/{s}/releases/" + (f"#{urllib.parse.quote(tag, safe='')}" if tag else "")
        return None

    def rewrite(self, html: str, repo: str, doc_path: str = "README.md") -> str:
        info = self.repos[repo]
        branch = info["branch"]
        here = posixpath.dirname(doc_path)

        def one(m):
            attr, url = m.group(1), m.group(2)
            if not url or url.startswith(("#", "mailto:", "data:")):
                return m.group(0)
            if url.startswith(("http://", "https://")):
                signed = SIGNED.match(url)
                if signed:
                    url = "https://github.com/user-attachments/assets/" + signed.group(1)
                g = self.gh.match(url)
                if g and attr == "src":
                    b = re.match(r"^/(?:blob|raw)/(.+)$", g.group(2) or "")
                    if b:
                        return f'src="https://raw.githubusercontent.com/{self.org}/{g.group(1)}/{b.group(1)}"'
                    return m.group(0)
                if g:
                    site = self._ours(g.group(1), g.group(2), g.group(4))
                    if site:
                        return f'{attr}="{site.replace(chr(34), "&quot;")}"'
                return f'{attr}="{url}"' + (' data-ext="1"' if attr == "href" else "")
            if url.startswith("/"):   # root-relative github.com path, e.g. /watchthelight-labs/x/issues/3
                return one(re.match(ATTR, f'{attr}="https://github.com{url}"'))
            # relative to the file this HTML came from
            path, _, anchor = url.partition("#")
            path = urllib.parse.unquote(path.split("?")[0])
            target = posixpath.normpath(posixpath.join(here, path)) if path else doc_path
            if target.startswith("../"):
                return f'{attr}="https://github.com/{self.org}/{repo}"' + (' data-ext="1"' if attr == "href" else "")
            if attr == "src":
                return f'src="https://raw.githubusercontent.com/{self.org}/{repo}/{branch}/{urllib.parse.quote(target)}"'
            if target.lower().endswith(".md") and (target in info["docs"] or target.lower() == "readme.md"):
                return f'href="{md_page(info["slug"], target)}' + (f"#{anchor}" if anchor else "") + '"'
            kind = "blob" if "." in posixpath.basename(target) else "tree"
            return f'href="https://github.com/{self.org}/{repo}/{kind}/{branch}/{urllib.parse.quote(target)}" data-ext="1"'

        def srcset(m):
            if "data:" in m.group(1):   # a data address holds commas; it needs no rewrite anyway
                return m.group(0)
            out = []
            for cand in re.split(r"\s*,\s*", m.group(1).strip()):
                url, _, desc = cand.partition(" ")
                if url:
                    out.append(one(ATTR.match(f'src="{url}"'))[5:-1] + (" " + desc.strip() if desc.strip() else ""))
            return f'srcset="{", ".join(out)}"'

        # GitHub prefixes ids with "user-content-"; strip it so #anchors work on the site
        html = TAG.sub(lambda t: OWN_ID.sub(r'\1="', SRCSET.sub(srcset, ATTR.sub(one, t.group(0)))), html)
        # leaving the site: new tab, no opener, and a small arrow (merged into whatever the tag already has)
        return re.sub(r"<a\b[^>]*>", ext_tag, html)


def ext_tag(m):
    tag = m.group(0)
    if 'data-ext="1"' not in tag:
        return tag
    tag = re.sub(r'\s(?:data-ext|target|rel)="[^"]*"', "", tag)
    if re.search(r'\sclass="', tag):
        tag = re.sub(r'\sclass="([^"]*)"', r' class="\1 ext"', tag, count=1)
    else:
        tag = tag[:-1] + ' class="ext">'
    return tag[:-1] + ' target="_blank" rel="noopener">'
