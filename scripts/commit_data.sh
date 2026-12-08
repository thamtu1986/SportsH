#!/usr/bin/env bash
# Commit + push các file dữ liệu, chỉ khi nội dung thật sự đổi (bỏ qua updated_at).
# Xung đột push: lấy lại origin, ghi lại dữ liệu mới lên trên, thử lại (không dùng -X theirs).
set -euo pipefail

BRANCH="${GITHUB_REF_NAME:-main}"
MAX_TRIES=4
FILES=(matches.json channels.json scores.json)
# scores.json: fixtures_fetched_at / live_fetched_at điều khiển quota API nên KHÔNG được bỏ qua.
declare -A IGNORE=([matches.json]="updated_at" [channels.json]="updated_at" [scores.json]="updated_at")

git config user.name "SportsH Bot"
git config user.email "bot@sportsh.local"

# Bước 1: chọn file có thay đổi thật so với HEAD hiện tại (file chỉ khác timestamp bị khôi phục về HEAD).
STASH="$(mktemp -d)"
CANDIDATES=()
for f in "${FILES[@]}"; do
  [ -f "$f" ] || continue
  # shellcheck disable=SC2086
  if python3 scripts/data_changed.py "$f" --ignore ${IGNORE[$f]}; then
    cp "$f" "$STASH/$f"
    CANDIDATES+=("$f")
  fi
done
if [ ${#CANDIDATES[@]} -eq 0 ]; then
  echo "No meaningful data changes (timestamp-only diffs ignored)"
  exit 0
fi

# Bước 2: commit + push; thua race → resync origin, ghi lại CHỈ các file candidate, thử lại.
for attempt in $(seq 1 "$MAX_TRIES"); do
  CHANGED=""
  for f in "${CANDIDATES[@]}"; do
    cp "$STASH/$f" "$f"
    # shellcheck disable=SC2086
    if python3 scripts/data_changed.py "$f" --ignore ${IGNORE[$f]}; then
      git add "$f"
      CHANGED="$CHANGED ${f%.json}"
    fi
  done
  if [ -z "$CHANGED" ]; then
    echo "Remote already has equivalent data — nothing to push"
    exit 0
  fi
  git commit -m "chore: update$CHANGED"
  if git push origin "HEAD:$BRANCH"; then
    echo "Committed:$CHANGED"
    exit 0
  fi
  echo "WARN: push failed (attempt $attempt/$MAX_TRIES) — resync with origin and retry"
  git fetch origin "$BRANCH"
  git reset --hard "origin/$BRANCH"
  sleep $((attempt * 3))
done
echo "ERROR: could not push data after $MAX_TRIES attempts"
exit 1
