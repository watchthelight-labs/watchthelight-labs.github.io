# <wtl> project: watchthelight-labs.github.io | file: sitegen/warn.py | author: watchthelight </wtl>
"""Problems the build works around. Each one is printed as a GitHub Actions warning (it shows on the run's summary)
and kept in WARNINGS, so the build can say how many there were at the end."""
WARNINGS = []


def warn(msg: str):
    WARNINGS.append(msg)
    print(f"::warning::{msg}", flush=True)
