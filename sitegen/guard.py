# <wtl> project: watchthelight-labs.github.io | file: sitegen/guard.py | author: watchthelight </wtl>
"""Names that must not appear on any page (a private repository, say). The list is not kept in this public repo: it is
read from the environment (WTL_PRIVATE_NAMES, comma separated; in Actions a secret). Only page paths and counts are
reported, never the name itself, because the build log is public too."""
from pathlib import Path


def names_from_env(env) -> list:
    return [n.strip() for n in env.get("WTL_PRIVATE_NAMES", "").split(",") if n.strip()]


def leaks(root: Path, names: list) -> list:
    """[(path relative to root, number of hits)] for every text file that holds one of the names, case ignored."""
    low = [n.lower() for n in names]
    out = []
    for f in sorted(f for f in Path(root).rglob("*") if f.suffix in (".html", ".json", ".xml", ".txt")):
        text = f.read_text(encoding="utf-8", errors="replace").lower()
        n = sum(text.count(x) for x in low)
        if n:
            out.append((f.relative_to(root).as_posix(), n))
    return out
