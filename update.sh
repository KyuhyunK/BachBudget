#!/bin/bash
# Re-check all prices and put them on the website.
# Usage:  ./update.sh            (a Chrome window opens for a few minutes; leave it alone)
#         ./update.sh --headless (same, without showing the window)
set -e
cd "$(dirname "$0")"
echo "=== $(date '+%Y-%m-%d %H:%M') ==="

if [ "$(date +%Y%m%d)" -gt 20270227 ]; then
  echo "The trip is over, so prices are no longer checked."
  exit 0
fi

# pick up anything changed on GitHub first, so the push below can't be rejected
if git remote get-url origin >/dev/null 2>&1; then
  git pull -q --rebase --autostash || echo "(could not pull from GitHub; continuing)"
fi

if [ ! -x .venv/bin/python ]; then
  echo "First run: installing the scraper (about 150 MB)..."
  python3 -m venv .venv
  .venv/bin/pip install -q playwright
fi

.venv/bin/python scraper/scrape.py "$@"

if git remote get-url origin >/dev/null 2>&1; then
  git add data.js
  if git diff --cached --quiet; then
    echo "Prices unchanged; nothing to publish."
  else
    git commit -q -m "Update prices $(date '+%b %d %H:%M')"
    git push -q && echo "Published. The website updates in about a minute."
  fi
else
  echo "Saved locally (no GitHub repo connected yet). Open index.html to view."
fi
