# <wtl> project: watchthelight-labs.github.io | file: sitegen/guard.py | author: watchthelight </wtl>
"""Names that must not appear on any page (a private repository, say). The list is not kept in this public repo: it is
read from the environment (WTL_PRIVATE_NAMES, comma separated; in Actions a secret). The build only warns, because
a stranger who knows a name could otherwise stop every deploy by writing it in a comment. A warning gives the number
of the name in the list and the page's address with the name replaced by ***, never the name itself, because the
build log is public too."""
import json
import re
import unicodedata
import urllib.parse
from html import unescape
from pathlib import Path

HYPHENS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"   # hyphen variants
INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060-\u2064\ufeff\u180e\u202a-\u202e]")
TAGS = re.compile(r"<[^>]*>")
BINARY = {".png", ".jpg", ".gif", ".ico", ".woff", ".woff2", ".ttf"}


def names_from_env(env) -> list:
    return [n.strip() for n in env.get("WTL_PRIVATE_NAMES", "").split(",") if n.strip()]


def env_warning(env):
    """One warning when the check is off in CI, where it was meant to be on (the secret is missing, empty or renamed). Not in a
    pull request: its job has no secret by design."""
    if env.get("GITHUB_ACTIONS") == "true" and env.get("GITHUB_EVENT_NAME") != "pull_request" and not names_from_env(env):
        return "WTL_PRIVATE_NAMES is empty: the check for private names is OFF in this run"
    return None


def fold(text: str) -> str:
    """The text as a reader sees it, for comparing: no zero-width characters, hyphen variants as '-', one case."""
    text = unicodedata.normalize("NFKC", INVISIBLE.sub("", text))
    return re.sub(f"[{HYPHENS}]", "-", text).casefold()


def decode(text: str) -> str:
    """Entities resolved and percent-decoding undone, as often as it changes anything (a name written as &#37;53 too)."""
    for _ in range(4):
        new = urllib.parse.unquote(unescape(text))
        if new == text:
            break
        text = new
    return text


def views(text: str) -> list:
    """The raw text (a name in an attribute) and the text with the tags taken out (a name split by markup), both decoded."""
    return [fold(decode(text)), fold(decode(TAGS.sub("", text)))]


def hits(text: str, names: list) -> list:
    """How often each of the (already folded) names is in the text, whichever way it is written: a list, one count per name."""
    seen = views(text)
    return [max(v.count(n) for v in seen) if n else 0 for n in names]


def hide(path: str, names: list) -> str:
    """The path with every name (any case, any hyphen) replaced by ***; the whole path is hidden if one still reads through."""
    out = path
    for n in names:
        rx = "".join(f"[-{HYPHENS}]" if c == "-" else re.escape(c) for c in n)
        out = re.sub(rx, "***", out, flags=re.I)
    return "(address hidden)" if any(n in fold(decode(out)) for n in names) else out


def leaks(root: Path, names: list) -> list:
    """[(address relative to root with the names hidden, number of the name in the list from 1, hits)] for every file written
    under root (pictures only by their address) that holds one of the names."""
    root = Path(root)
    folded = [fold(n) for n in names]
    out = []
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root).as_posix()
        count = hits(rel, folded)
        if f.suffix.lower() not in BINARY:
            text = f.read_text(encoding="utf-8", errors="replace")
            if f.suffix == ".json":
                try:
                    text = json.dumps(json.loads(text), ensure_ascii=False)   # \u escapes read as the letters they are
                except ValueError:
                    pass
            count = [max(a, b) for a, b in zip(count, hits(text, folded))]
        shown = hide(rel, [n for n in folded if n])
        out += [(shown, k, n) for k, n in enumerate(count, 1) if n]
    return out
