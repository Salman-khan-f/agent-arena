#!/usr/bin/env bash
# fetch: get the last published stock analysis.
# push:  save results to main, and the page's data to the live-data branch.
# live-data keeps only its newest version, so the repository stays small.
set -euo pipefail
if [ "$1" = fetch ]; then
  mkdir -p public
  if git fetch -q --depth 1 origin live-data; then
    for f in stocks.json analyst.json; do
      git show "FETCH_HEAD:$f" > "public/$f" 2>/dev/null || rm -f "public/$f"
    done
  else
    echo "no live data published yet"
  fi
  exit 0
fi
git config user.name "arena-bot"
git config user.email "bot@users.noreply.github.com"
git add state.json universe.json history.csv group_history.csv trades.csv reviews.csv
if git diff --cached --quiet; then
  echo "nothing to commit"
else
  git commit -q -m "daily update"
  git pull -q --rebase origin main
  git push -q origin HEAD:main
fi
export GIT_INDEX_FILE="$(mktemp -u)"
git add -f public/live.json public/stocks.json
if [ -f public/analyst.json ]; then git add -f public/analyst.json; fi
tree=$(git write-tree --prefix=public/)
commit=$(git commit-tree "$tree" -m "live data")
git push -q --force origin "$commit:refs/heads/live-data"
