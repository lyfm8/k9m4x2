# HƯỚNG DẪN THIẾT LẬP & VIỆC CẦN LÀM TIẾP THEO (MANUAL SETUP)

> **Cam kết 0 đồng:** Dự án đang chạy hoàn toàn trên **Google Gemini API Free Tier** và **GitHub Actions (Public Repository)**. Không bật Google Cloud Billing, không dùng thẻ thanh toán.

---

## 0. TRẠNG THÁI HIỆN TẠI (ĐÃ LÀM XONG vs CÒN PHẢI LÀM)

### Đã hoàn thành và kiểm chứng thực tế

- [x] **Môi trường & 0 đồng:** Đã xác minh Gemini File Search Store + `gemini-embedding-001` + `gemini-3.5-flash-lite` đều miễn phí (`Free of charge`, hạn mức 1 GB) trên Free Tier.
- [x] **Scrape & Markdown (Phase 1):** Đã thu thập **399 / 399** bài viết hợp lệ từ `https://support.optisigns.com` (2.65 MB), giữ nguyên heading/code block/bảng/link, xóa nav/ads, 100% có dòng `Article URL:`.
- [x] **Gemini File Search Store (Phase 2 — API upload):**
  - Store ID thực tế: `fileSearchStores/optibotkb-3vatc4vrm8ui`
  - Đã upload toàn bộ **399 / 399** bài viết bằng Python SDK (`upload_to_file_search_store`, `max_tokens_per_chunk=400`, `max_overlap_tokens=50`).
  - Đã kiểm chứng delta sync lần 2: `Added: 0, Updated: 0, Skipped: 399` (9.25s).
  - Đã chạy `--sanity-check` qua API (`logs/sanity_check.json`): câu hỏi *"How do I add a YouTube video?"* trả lời đúng 5 bullet points + trích dẫn URL thật; câu hỏi ngoài tài liệu không bịa đặt.
- [x] **Docker (Phase 3):** Đã build thành công `kb-sync:local` và chạy kiểm chứng thực tế:
  - `docker run -e API_KEY=... kb-sync:local` → `exit 0` (`Skipped: 399`, `9.69s`)
  - `docker run -e API_KEY=... kb-sync:local main.py` → `exit 0` (`Skipped: 399`, `8.45s`)
  - Thiếu `API_KEY` → thoát lỗi `exit 1`.
- [x] **GitHub Public Repo & Secrets (Phase 7):**
  - Repository Public tên khó đoán: https://github.com/lyfm8/k9m4x2
  - Đã push nhánh `main` (10+ Conventional Commits sạch, 0 secret leak trong Git history).
  - Đã tạo nhánh persistence `automation-state` (chỉ chứa `state/sync_state.json`, không chứa key): https://github.com/lyfm8/k9m4x2/tree/automation-state
  - Đã cấu hình sẵn GitHub Secret **`GEMINI_API_KEY`** và GitHub Variable **`GEMINI_STORE_ID=fileSearchStores/optibotkb-3vatc4vrm8ui`**.
- [x] **GitHub Actions Daily Job (Phase 4):**
  - Workflow: https://github.com/lyfm8/k9m4x2/actions/workflows/daily-job.yml (lịch chạy mỗi ngày `01:17 UTC` = `08:17` giờ Việt Nam).
  - Đã chạy thực tế **Run #1 — `success`** (36s, container 8.44s, `Skipped: 399`): https://github.com/lyfm8/k9m4x2/actions/runs/52307722382
  - Đã tự động upload artifact log `optibot-daily-logs-1` và tự cập nhật nhánh `automation-state`.
- [x] **Bonus Tests (Phase 6):** `41 / 41` tests `PASSED`, coverage **89%** trên `src/optibot`.

### Việc BẠN CẦN LÀM TIẾP THEO (còn 1 việc bắt buộc + 1 chỉnh nhẹ)

1. **[BẮT BUỘC] Chụp screenshot thật trên Google AI Studio & lưu vào repo** *(xem chi tiết từng bước ở Mục D bên dưới)*:
   - Mở https://aistudio.google.com/, dán đúng System Prompt nguyên văn, kết nối Store `fileSearchStores/optibotkb-3vatc4vrm8ui`, hỏi `"How do I add a YouTube video?"`.
   - Chụp ảnh màn hình rõ câu hỏi + câu trả lời + URL trích dẫn (đảm bảo **không lộ API key**).
   - Lưu ảnh tại: `c:\Users\ADMIN\Documents\workshop\optisign\docs\screenshots\assistant-youtube-sanity-check.png`
   - Nhắn lại cho trợ lý (hoặc tự `git add`, cập nhật `README.md`, `git commit`, `git push`) để nhúng ảnh vào `README.md` và hoàn tất 100%.
2. **[KHUYẾN NGHỊ NHẸ — 10 giây] Cập nhật 2 dòng trong file `.env` local bạn đang mở:**
   ```env
   GEMINI_STORE_ID=fileSearchStores/optibotkb-3vatc4vrm8ui
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
   *(Để khi bạn chạy `python main.py --ask "..."` hoặc `--sanity-check` ở máy local sẽ dùng model `gemini-3.5-flash-lite` tuân thủ tốt giới hạn 5 bullet points và trích dẫn URL.)*
3. **[KHI NỘP BÀI] Kiểm tra lần cuối & gửi link repository:**
   - Mở https://github.com/lyfm8/k9m4x2 để kiểm tra `README.md` hiển thị đẹp (≤ 1 trang, có ảnh screenshot và link Actions chạy xanh).
   - Gửi link `https://github.com/lyfm8/k9m4x2` cho nhà tuyển dụng.

---

## D. HƯỚNG DẪN CHI TIẾT BƯỚC BẠN CẦN LÀM: CHỤP SCREENSHOT GOOGLE AI STUDIO

1. Mở trình duyệt và truy cập: https://aistudio.google.com/
2. Đăng nhập đúng tài khoản Google đã tạo API key Free Tier.
3. Tạo một **Chat** (Prompt) mới.
4. Ở cột cấu hình bên phải, chọn model miễn phí hỗ trợ File Search:
   - Khuyên dùng: **Gemini 3.5 Flash-Lite** (hoặc **Gemini 2.5 Flash**).
5. Mở ô **System instructions** và dán **chính xác nguyên văn** đoạn sau (không thêm/bớt/dịch bất kỳ ký tự nào):

```text
You are OptiBot, the customer-support bot for OptiSigns.com.

• Tone: helpful, factual, concise.

• Only answer using the uploaded docs.

• Max 5 bullet points; else link to the doc.

• Cite up to 3 "Article URL:" lines per reply.
```

6. Kết nối File Search Store đã upload bằng API:
   - Trong phần **Tools** (cột bên phải), bật **File Search** và chọn Store đã tạo sẵn:
     - Display name: `optibot-kb`
     - Store ID: `fileSearchStores/optibotkb-3vatc4vrm8ui`
   - **Lưu ý quan trọng:** Không kéo-thả upload thủ công file Markdown trên UI để thay thế việc upload qua API (toàn bộ 399 bài đã được upload qua API sẵn vào Store trên rồi).
   - *Trường hợp giao diện AI Studio tại tài khoản của bạn chưa hiển thị dropdown chọn File Search Store đã tạo qua API:* Bạn có thể mở tab **Code / Build / API** trong AI Studio trỏ đúng tới `file_search_store_names: ["fileSearchStores/optibotkb-3vatc4vrm8ui"]`, hoặc báo lại tôi để hỗ trợ kiểm tra cách hiển thị mới nhất trên giao diện AI Studio.
7. Nhập chính xác câu hỏi kiểm thử sau vào khung chat và nhấn **Run**:
   ```text
   How do I add a YouTube video?
   ```
8. Kiểm tra câu trả lời đạt đủ 4 tiêu chí trước khi chụp ảnh:
   - Hướng dẫn đúng theo bài *How to Use YouTube with OptiSigns* (`Files/Assets` → `Apps` → `YouTube` → dán URL → `Save`).
   - Ngắn gọn, tối đa **5 bullet points**.
   - Có trích dẫn URL thật trỏ tới `https://support.optisigns.com/hc/en-us/articles/360051014713...`.
   - Không hiển thị API key ở bất kỳ góc nào trên màn hình.
9. Chụp ảnh màn hình (`Win + Shift + S`) và lưu file vào đúng đường dẫn:
   ```text
   c:\Users\ADMIN\Documents\workshop\optisign\docs\screenshots\assistant-youtube-sanity-check.png
   ```
10. Nhắn cho tôi biết đã lưu ảnh xong (tôi sẽ kiểm tra ảnh không lộ key, nhúng ảnh trực tiếp vào `README.md`, commit và push lên `https://github.com/lyfm8/k9m4x2`), hoặc bạn có thể tự chạy trong PowerShell:
    ```powershell
    git add docs/screenshots/assistant-youtube-sanity-check.png
    git commit -m "docs: add verified Google AI Studio assistant screenshot"
    git push origin main
    ```

---

## TÀI LIỆU THAM KHẢO & VẬN HÀNH SAU NÀY

### A. Đổi / Tạo mới Gemini API Key (Free Tier — 0 đồng)
*(Bạn đã làm xong bước này — chỉ cần xem lại khi muốn xoay vòng/đổi key mới.)*
1. Truy cập https://aistudio.google.com/apikey → **Create API key** → chọn project **Free** (**không bật Billing**).
2. Cập nhật file `.env` local (không commit `.env` lên Git):
   ```powershell
   notepad .env
   ```
3. Kiểm tra key đã nạp (không in key ra màn hình):
   ```powershell
   .\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from optibot.config.settings import load_settings; s = load_settings(); print('API_KEY loaded:', bool(s.api_key), 'model:', s.gemini_model)"
   ```
4. Nếu đổi API key mới, nhớ cập nhật lại GitHub Secret:
   ```powershell
   gh secret set GEMINI_API_KEY --repo lyfm8/k9m4x2
   ```

### B. Kiểm tra Gemini File Search Store & Chatbot ở Local
```powershell
.\.venv\Scripts\Activate.ps1

# Xem tóm tắt lần chạy gần nhất
Get-Content logs\last_summary.txt

# Hỏi thử chatbot câu hỏi bất kỳ từ Store đã upload
python main.py --ask "How do I add a YouTube video?"

# Chạy bộ kiểm tra 2 câu hỏi (YouTube + chống hallucination) -> lưu logs\sanity_check.json
python main.py --sanity-check
```

### C. Quản lý GitHub Actions, Logs & Artifacts
- **Xem lịch sử chạy Daily Job:** https://github.com/lyfm8/k9m4x2/actions/workflows/daily-job.yml
- **Chạy thủ công ngay lập tức:** Vào link trên → nhấn **Run workflow** → chọn nhánh `main` → nhấn **Run workflow**.
- **Xem Logs & tải Artifact:** Nhấn vào một lần chạy bất kỳ (ví dụ [Run #1](https://github.com/lyfm8/k9m4x2/actions/runs/52307722382)) → xem ngay bảng `OPTIBOT DAILY JOB SUMMARY` ở mục **Summary**, kéo xuống mục **Artifacts** để tải file `optibot-daily-logs-<số>`.
- **Xem trạng thái persistence:** https://github.com/lyfm8/k9m4x2/blob/automation-state/state/sync_state.json
- **Lịch chạy tự động:** `17 1 * * *` (**01:17 UTC** = **08:17 sáng giờ Việt Nam, UTC+7**). Lưu ý: GitHub Actions cron có thể trễ vài phút tùy tải hệ thống của GitHub.

### E. Xử lý sự cố (Troubleshooting)

| Sự cố | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `Authentication failed (401/403)` / `API_KEY_INVALID` | API key sai hoặc đã bị thu hồi | Tạo key mới trên AI Studio, cập nhật `.env` và chạy `gh secret set GEMINI_API_KEY --repo lyfm8/k9m4x2`. |
| `429 RESOURCE_EXHAUSTED` / Quota exceeded | Vượt giới hạn RPM/RPD của Free Tier | Đợi 1–2 phút (RPM) hoặc chạy lại sau khi reset quota; các bài đã upload trước đó đã có checkpoint trong `state/sync_state.json` nên sẽ tự động skip. |
| `File Search Store not found (404)` | Store bị xóa hoặc sai `GEMINI_STORE_ID` | Xóa `GEMINI_STORE_ID` trong `.env` và GitHub Variables, xóa `store_id` trong `state/sync_state.json` để job tự tạo Store mới. |
| `Missing required GitHub Secret: GEMINI_API_KEY` | Thiếu Secret trên GitHub | Vào **Settings → Secrets and variables → Actions** trên `lyfm8/k9m4x2` và tạo secret `GEMINI_API_KEY`. |
| Docker lỗi `open //./pipe/dockerDesktopLinuxEngine` | Docker Desktop trên Windows chưa khởi động | Mở **Docker Desktop**, chờ trạng thái **Engine running**, sau đó chạy lại lệnh `docker`. |
| `503 UNAVAILABLE` / `504 DEADLINE_EXCEEDED` khi gọi model | Model tạm quá tải | Thử lại sau vài giây hoặc chuyển sang `GEMINI_MODEL=gemini-2.5-flash` trong `.env`. |
| Push conflict trên nhánh `automation-state` | Chạy đồng thời hoặc sửa tay nhánh state | Workflow đã bật `concurrency` và tự retry 3 lần; kiểm tra tab Actions không có job trùng rồi chạy lại `workflow_dispatch`. |

### F. Các lệnh chạy Local nhanh

#### Windows PowerShell
```powershell
# Kích hoạt môi trường ảo
.\.venv\Scripts\Activate.ps1

# 1. Chỉ scrape & tạo Markdown (không gọi Gemini API)
python main.py --scrape-only

# 2. Chạy đồng bộ delta đầy đủ
python main.py

# 3. Chạy kiểm thử Pytest + coverage
pytest -v --cov=src/optibot --cov-report=term-missing

# 4. Build và chạy Docker (cần Docker Desktop đang bật)
docker build -t kb-sync:local .
docker run --rm -e API_KEY="YOUR_KEY" -v "${PWD}\state:/app/state" -v "${PWD}\logs:/app/logs" kb-sync:local
```

#### Linux / macOS (Bash)
```bash
source .venv/bin/activate
python main.py --scrape-only
python main.py
pytest -v --cov=src/optibot --cov-report=term-missing
docker build -t kb-sync:local .
docker run --rm -e API_KEY="$API_KEY" -v "$PWD/state:/app/state" -v "$PWD/logs:/app/logs" kb-sync:local
```
