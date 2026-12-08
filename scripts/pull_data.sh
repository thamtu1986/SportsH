#!/usr/bin/env bash
# Kéo snapshot dữ liệu mới nhất từ nhánh `data` về working tree (nếu nhánh/file tồn tại).
# Nhánh chưa có → giữ nguyên file đang có trong working tree (seed trên main khi mới migrate).
set -uo pipefail
DATA_BRANCH="${DATA_BRANCH:-data}"
FILES=(matches.json channels.json scores.json)

if ! git fetch --depth=1 origin "$DATA_BRANCH" 2>/dev/null; then
  echo "pull_data: nhánh '$DATA_BRANCH' chưa có — dùng file trong working tree (nếu có)"
  exit 0
fi
for f in "${FILES[@]}"; do
  # cat-file -e: tránh tạo file rỗng khi file chưa có trên nhánh data
  if git cat-file -e "FETCH_HEAD:$f" 2>/dev/null; then
    git show "FETCH_HEAD:$f" > "$f"
    echo "pull_data: $f <- origin/$DATA_BRANCH"
  fi
done
