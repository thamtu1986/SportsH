#!/usr/bin/env bash
set -euo pipefail

DATA_BRANCH="${DATA_BRANCH:-data}"
FILES=(matches.json channels.json scores.json)

if ! git fetch --depth=1 origin "$DATA_BRANCH" 2>/dev/null; then
  echo "pull_data: nhánh '$DATA_BRANCH' chưa có — dùng file trong working tree (nếu có)"
  exit 0
fi

FETCH_SHA="$(git rev-parse FETCH_HEAD)"

for f in "${FILES[@]}"; do
  if git cat-file -e "$FETCH_SHA:$f" 2>/dev/null; then
    tmp_file="$(mktemp)"
    git show "$FETCH_SHA:$f" > "$tmp_file"
    if [ -s "$tmp_file" ] && python3 -m json.tool "$tmp_file" >/dev/null 2>&1; then
      mv "$tmp_file" "$f"
      echo "pull_data: $f <- origin/$DATA_BRANCH"
    else
      rm -f "$tmp_file"
      echo "pull_data: bỏ qua $f vì dữ liệu trên $DATA_BRANCH rỗng hoặc sai JSON"
    fi
  fi
done
