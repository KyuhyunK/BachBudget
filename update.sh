#!/bin/bash
# Re-check all prices and put them on the website.
# Usage:  ./update.sh            (a Chrome window opens for a few minutes; leave it alone)
#         ./update.sh --headless (same, without showing the window)
set -e
cd "$(dirname "$0")"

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
