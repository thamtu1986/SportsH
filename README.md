# SportsH

Trang tổng hợp lịch và tỷ số thể thao trực tiếp (bóng đá, bóng rổ, quần vợt, bida…), chạy tĩnh trên GitHub Pages.

## Kiến trúc

- **Nhánh `main`**: chỉ chứa code (`index.html`, `scripts/`, `tests/`, `worker/`, workflow). Không chứa dữ liệu.
- **Nhánh `data`**: snapshot `matches.json`, `channels.json`, `scores.json` do workflow `update-matches.yml` (cron mỗi 10 phút) tạo và force-push bằng `scripts/publish_data.sh`; chỉ publish khi nội dung đổi thật.
- **GitHub Pages**: `pages.yml` deploy `index.html` cùng snapshot; chỉ deploy khi có thay đổi đáng kể hoặc heartbeat theo giờ.
- **Worker (tuỳ chọn)**: `worker/soop-proxy.js` là proxy CORS cho API SOOP Billiards. URL của nó nằm ở hằng `SOOP_API_BASE` trong `index.html`; để trống thì tắt poll tỷ số trực tiếp.

## Thiết lập

- Secret `API_FOOTBALL_KEY` (tuỳ chọn): bật bước `enrich_scores.py`; không có thì bước này tự bỏ qua.
- Env `SOOP_TZ_HOURS` (tuỳ chọn): đặt tay múi giờ của lịch SOOP khi không suy luận được.

## Chạy test

```
pip install pytest
python -m pytest -q tests
```

## Lưu ý vận hành

- Tên đội bị nguồn dịch hỏng: thêm quy tắc vào `MISTRANSLATED_NAMES` (`scripts/sportsh_lib.py`) và `fixTeamName()` (`index.html`).
- Poll SOOP tự tắt sau 3 lần lỗi liên tiếp; tải lại trang để bật lại.
- Lịch sử thay đổi: xem `VERSION.txt`.
