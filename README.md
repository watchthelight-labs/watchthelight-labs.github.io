<!-- <wtl> project: watchthelight-labs.github.io | file: README.md | author: watchthelight </wtl> -->
# labs.watchthelight.org

The site for [watchthelight-labs](https://github.com/watchthelight-labs), live at **https://labs.watchthelight.org**.

Every public repo of the org gets its own pages: the README, every other markdown file, the releases, and each issue with its comments. Links between them stay on the site. Links to code files, downloads and other people's sites open GitHub or that site in a new tab, marked with an arrow.

## How it's built

- `sitegen/fetch.py` gets each README, markdown file, release note and issue from the GitHub API already rendered to HTML, so tables, callouts and code look the way GitHub shows them. A full build is about 440 API calls (the token allows 1,000 an hour); a rate limit is waited out (at most 15 minutes in all, then the build fails), a file that is too large for GitHub to render (over 1 MB) shows a link instead. Any other error, and a repo with a README but no complete file tree, stops the build, so the old site stays up.
- `sitegen/links.py` rewrites `github.com/watchthelight-labs/...` links and relative `.md` links to the matching site page, points relative images at `raw.githubusercontent.com`, and marks everything else as leaving the site.
- `src/page.html` is the one shell (header, nav, starfield) and `sitegen/render.py` has a template for each page type.
- `tools/og_image.py` draws the 1200x630 preview images, one for the site and one per repo, with the name over the starfield. Space Mono is in `tools/fonts/` under the SIL Open Font License.
- `tools/check_links.py` fails the build on a link to a page that doesn't exist, or on any home-page link that leaves the site. `tools/lint_text.py` checks the site's own text for em dashes and stock AI phrases.
- The pages show text that other people wrote, so `src/page.html` has a content security policy: only the two scripts in `src/` run, and nothing inline. A new script or font host has to be added there. The actions and packages in `deploy.yml` are pinned to commits and hashes (`requirements.txt`).
- A pull request runs the checks only (text lint, tests, a build and the link check) in a job that can read the repo and nothing else: it has no secret and no deploy step.
- `.github/workflows/deploy.yml` deploys to GitHub Pages on every push and on a schedule, so new repos, releases and issues show up without a commit. The schedule says every 6 hours, but GitHub starts such runs late, so a page can be a day old; the footer shows when it was built. A repo that `site.json` doesn't place yet lands under "More". GitHub switches scheduled workflows off after 60 days without repository activity, so the same file has a job that adds an empty commit (`tools/keepalive.py`) when the newest one is older than 30 days. If the schedule was switched off anyway, turn it on again with `gh workflow enable deploy`.

The look is the old uprooted.sh style: near-black, square tiles, sage green, monospace, and a square-pixel starfield (`src/starfield.js`) whose three depth layers follow the cursor and the scroll. It stays still when the system asks for reduced motion.

## Local preview

```sh
pip install pillow
python -m unittest discover -s tests -t .
python build.py --cache        # --cache keeps API answers in .cache/ for quick rebuilds
python tools/check_links.py
python -m http.server -d dist
```

`WTL_PRIVATE_NAMES` (comma separated; in Actions a repository secret of the same name, which `deploy.yml` passes to the build step) lists names that must not appear on any written file. The build compares on plain text: entities, percent-encoding, tags, zero-width characters and hyphen variants don't hide a name. It warns once per page and name, with the name's number in the list and the page address with the name replaced by `***`, and never prints the name. It warns only, so the build still passes: otherwise a stranger who knew a name could stop every deploy by writing it in a comment. In Actions, an empty list gives one warning that the check is off (not in a pull request, whose job has no secret). A name in `site.json` that is also on the list is hidden in the warning about it.
