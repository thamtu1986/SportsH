#!/usr/bin/env bash
# Publish dữ liệu lên nhánh `data` (orphan, 1 commit, force-push) — main không bao giờ chứa snapshot.
# Chỉ publish khi nội dung thật sự đổi (bỏ qua updated_at; scores.json giữ nguyên *_fetched_at vì điều khiển quota).
# Ghi `changed=true|false` vào $GITHUB_OUTPUT để workflow quyết định có deploy Pages không.
set -euo pipefail
DATA_BRANCH="${DATA_BRANCH:-data}"
FILES=(matches.json channels.json scores.json)
OUT="${GITHUB_OUTPUT:-/dev/null}"

git config user.name "SportsH Bot"
git config user.email "bot@sportsh.local"

HAVE_REMOTE=0
if git fetch --depth=1 origin "$DATA_BRANCH" 2>/dev/null; then
  HAVE_REMOTE=1
  REF=FETCH_HEAD
fi

CHANGED=""
for f in "${FILES[@]}"; do
  [ -f "$f" ] || continue
  if [ "$HAVE_REMOTE" = 1 ] && git cat-file -e "$REF:$f" 2>/dev/null; then
    python3 scripts/data_changed.py "$f" --ref "$REF" --ignore updated_at || { [ $? -eq 1 ] && continue; exit 2; }
  fi
  CHANGED="$CHANGED ${f%.json}"
done

if [ -z "$CHANGED" ]; then
  echo "No meaningful data changes (timestamp-only diffs ignored)"
  echo "changed=false" >> "$OUT"
  exit 0
fi

# Dựng tree trong index tạm (dùng được credential của actions/checkout trong repo này).
IDX="$(mktemp -u)"
export GIT_INDEX_FILE="$IDX"
for f in "${FILES[@]}"; do
  if [[ " $CHANGED " == *" ${f%.json} "* ]]; then
    blob="$(git hash-object -w "$f")"
  elif [ "$HAVE_REMOTE" = 1 ] && git cat-file -e "$REF:$f" 2>/dev/null; then
    blob="$(git rev-parse "$REF:$f")"   # file không đổi: giữ bản (và timestamp) đang có trên nhánh data
  else
    continue
  fi
  git update-index --add --cacheinfo "100644,$blob,$f"
done
TREE="$(git write-tree)"
unset GIT_INDEX_FILE
rm -f "$IDX"
COMMIT="$(git commit-tree "$TREE" -m "data:$CHANGED ($(date -u +%Y-%m-%dT%H:%MZ))")"

for attempt in 1 2 3; do
  if git push --force origin "$COMMIT:refs/heads/$DATA_BRANCH"; then
    echo "Published to $DATA_BRANCH:$CHANGED"
    echo "changed=true" >> "$OUT"
    exit 0
  fi
  echo "WARN: push failed (attempt $attempt/3)"
  sleep $((attempt * 3))
done
echo "ERROR: could not publish data"
exit 1
