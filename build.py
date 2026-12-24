#!/usr/bin/env python3
# <wtl> project: watchthelight-labs.github.io | file: build.py | author: watchthelight </wtl>
"""Build labs.watchthelight.org into dist/ from the org's public repos and site.json.

  python build.py [--cache]

Every repo gets its own pages: README, every other markdown file, releases, issues and each issue thread, all
rendered by GitHub and with links to our own content pointed back into the site (sitegen/links.py). GITHUB_TOKEN
(set in Actions) or `gh auth token` is used for the API. --cache keeps API answers in .cache/ for quick local
rebuilds. Needs Pillow for the link-preview images.
"""
import argparse
import html
import datetime as dt
import json
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

from sitegen.fetch import collect
from sitegen.guard import env_warning, fold, hide, leaks, names_from_env
from sitegen.links import Linker, md_page
from sitegen.render import Pages
from sitegen.warn import WARNINGS, warn

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import og_image  # noqa: E402

ROOT = Path(__file__).resolve().parent
SRC, DIST = ROOT / "src", ROOT / "dist"


REPO_FILES = {"og.png"}   # files the build writes into every repo's folder; a page can't have that name


def clashes(url: str) -> bool:
    """True when the folder of this page address would have to sit on a file the build writes (og.png.md -> /Repo/og.png/)"""
    parts = urllib.parse.unquote(url).strip("/").split("/")
    return len(parts) > 1 and parts[1] in REPO_FILES


def write(path: str, text: str, seen: dict, origin: str) -> bool:
    """path is a site URL ("/x/y/" or "/404.html"). False when another page or a file already has that address."""
    rel = urllib.parse.unquote(path.strip("/"))   # the URL may be percent-encoded; the folder name is not
    f = DIST / (rel if rel.endswith((".html", ".xml", ".txt")) else (rel + "/index.html" if rel else "index.html"))
    if f in seen:
        warn(f"two pages want {path}: {seen[f]} and {origin}; keeping the first")
        return False
    seen[f] = origin
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
    except (FileExistsError, NotADirectoryError):   # a file is where this page needs a folder
        warn(f"{origin} wants {path}, where a file is; leaving it out")
        return False
    f.write_text(text, encoding="utf-8", newline="\n")
    return True


def redirect_page(target: str) -> str:
    t = html.escape(target, quote=True)
    ext = ' class="ext"' if target.startswith("https://github.com/") else ""   # the link checker asks for the mark
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Moved to {t}</title><link rel="canonical" href="{t}">'
            f'<meta http-equiv="refresh" content="0; url={t}"><meta name="robots" content="noindex">'
            f'<script>location.replace("{t}" + location.hash)</script><p>Moved to <a{ext} href="{t}">{t}</a>.</p></html>\n')


def stubs(site: dict, urls: list):
    """(old path, target URL) for the pages of every renamed repo. A repo listed in "merged" went into another repo
    with its own issue numbers, file names and releases, so only its root means the same thing there; its releases
    stayed with the archived repo on GitHub (which also answers for the name it had before)."""
    merged = set(site.get("merged", []))
    for old, new in site.get("renamed", {}).items():
        for u in [u for u in urls if u.startswith(f"/{new}/")]:
            rest = u[len(new) + 2:]
            if old in merged and rest not in ("", "releases/"):
                continue
            target = site["url"] + u
            if old in merged and rest:
                target = f"https://github.com/{site['org']}/{old}/releases"
            yield f"/{old}/" + rest, target


def unknown_names(site: dict, live: set) -> list:
    """Warnings for a name in site.json that is not in the live repo list. The build goes on: a repo that was made
    private has to disappear from the site, not stop it. A "merged" name is an old repo, so it only has to be renamed."""
    out = []
    for g in site.get("groups", []):
        out += [f'site.json groups "{g["title"]}": {n} is not a public repo' for n in g["repos"] if n not in live]
    for n in re.findall(r"\{release:([\w.-]+)\}", site.get("featured", {}).get("next", "")):
        if n not in live:
            out.append(f"site.json featured next: {n} is not a public repo")
    for old, new in site.get("renamed", {}).items():
        if new not in live:
            out.append(f'site.json renamed "{old}": the new name {new} is not a public repo')
    out += [f"site.json merged: {n} has no entry in renamed" for n in site.get("merged", []) if n not in site.get("renamed", {})]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", action="store_true", help="reuse API answers saved in .cache/")
    a = ap.parse_args()
    site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
    skip = set(site["hidden"]) - {site["site_repo"]}
    repos, calls = collect(site["org"], skip, a.cache)
    for r in repos:
        r["slug"] = "site" if r["name"] == site["site_repo"] else r["name"]
        r["hidden"] = r["name"] in site["hidden"]
    for r in repos:   # a document that cannot be written is not a page, so nothing may link to it or list it
        for p in [p for p in r["docs"] if clashes(md_page(r["slug"], p))]:
            warn(f"{r['name']} {p}: its address is a file the build writes; leaving it out")
            del r["docs"][p]
            if p in r["stubbed"]:
                r["stubbed"].remove(p)
    private = [fold(n) for n in names_from_env(os.environ)]
    for w in unknown_names(site, {r["name"] for r in repos}):
        warn(hide(w, [n for n in private if n]))   # an entry may be a name that was made private: the log is public
    linker = Linker(site["org"], {r["name"]: {"slug": r["slug"], "branch": r["branch"], "docs": set(r["docs"]),
                                              "issues": {i["number"] for i in r["issues"]},
                                              "releases": bool(r["releases"])} for r in repos},
                    {old: new for old, new in site.get("renamed", {}).items() if old not in site.get("merged", [])})
    built = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pages = Pages(site, built)

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    for name in ("style.css", "starfield.js", "copy.js", "favicon.svg"):
        shutil.copy2(SRC / name, DIST / name)
    og_image.draw(DIST / "og.png", "watchthelight labs")

    seen, urls = {}, ["/", "/about/"]
    write("/", pages.home(repos), seen, "home")
    write("/about/", pages.about(), seen, "about")
    write("/404.html", pages.not_found(), seen, "404")
    for r in repos:
        n, s = r["name"], r["slug"]
        og_image.draw(DIST / s / "og.png", n, "watchthelight labs")
        write(f"/{s}/", pages.repo_page(r, linker.rewrite(r["readme_html"], n)), seen, f"{n} README")
        urls.append(f"/{s}/")
        for path, html_ in r["docs"].items():
            url = md_page(s, path)
            if write(url, pages.doc_page(r, path, html_ if path in r["stubbed"] else linker.rewrite(html_, n, path)), seen, f"{n} {path}"):
                urls.append(url)
        if r["releases"]:
            write(f"/{s}/releases/", pages.releases_page(r, linker), seen, f"{n} releases")
            urls.append(f"/{s}/releases/")
        if r["issues"]:
            write(f"/{s}/issues/", pages.issues_page(r), seen, f"{n} issues")
            urls.append(f"/{s}/issues/")
            for i in r["issues"]:
                write(f"/{s}/issues/{i['number']}/", pages.issue_page(r, i, linker), seen, f"{n} #{i['number']}")
                urls.append(f"/{s}/issues/{i['number']}/")

    # old repo names keep working: every page of a renamed repo gets a stub at its old path
    for path, target in stubs(site, urls):
        write(path, redirect_page(target), seen, f"{path} -> {target}")

    base = site["url"]
    (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{base}{u}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    (DIST / "CNAME").write_text(base.split("//", 1)[1] + "\n", encoding="utf-8")
    # the slim list the org profile README is generated from
    (DIST / "repos.json").write_text(json.dumps(
        [{k: r[k] for k in ("name", "url", "description", "language", "license", "stars", "pushed", "topics", "release")}
         for r in repos if not r["hidden"]], indent=1) + "\n", encoding="utf-8")
    off = env_warning(os.environ)
    if off:
        warn(off)
    for path, k, n in leaks(DIST, names_from_env(os.environ)):
        warn(f"{path}: {n} mention(s) of name no. {k} in WTL_PRIVATE_NAMES, which must stay private")
    print(f"built dist/: {len(seen)} pages from {len(repos)} repos, {calls} API calls, {len(WARNINGS)} warnings", file=sys.stderr)


if __name__ == "__main__":
    main()
