# HƯỚNG DẪN THIẾT LẬP THỦ CÔNG (MANUAL SETUP)

Tài liệu này hướng dẫn chi tiết từng bước các thao tác cần tài khoản, API key, xác thực hoặc thao tác trực tiếp của bạn trên **Windows (PowerShell)**.

> **Cam kết 0 đồng:** Dự án sử dụng **Google Gemini API Free Tier** và **GitHub Actions (Public Repository)**. Không bật Google Cloud Billing, không nhập thẻ thanh toán.

---

## A. Tạo và cấu hình Gemini API Key (Free Tier — 0 đồng)

### 1. Tạo API Key trên Google AI Studio
1. Mở trình duyệt và truy cập: https://aistudio.google.com/apikey
2. Đăng nhập bằng tài khoản Google cá nhân của bạn.
3. Nhấn nút **Create API key** (hoặc **Get API key** → **Create API key**).
4. Chọn **Create API key in new project** (hoặc một project chưa gắn Billing).
5. Kiểm tra cột **Plan**: đảm bảo hiển thị **Free** (KHÔNG nhấn **Set up billing** / **Upgrade**).
6. Nhấn **Copy** để sao chép API key (có dạng `AIza...`).

> **Bảo mật:** Không gửi API key vào khung chat, không dán vào mã nguồn, không commit file `.env` lên GitHub.

### 2. Lưu API Key vào môi trường local (Windows PowerShell)
Mở PowerShell tại thư mục dự án `c:\Users\ADMIN\Documents\workshop\optisign`:

```powershell
Copy-Item .env.sample .env
notepad .env
```

Trong file `.env`, thay dòng:
```env
API_KEY=your_gemini_api_key
```
bằng API key thật của bạn rồi lưu file (`Ctrl + S`).

### 3. Kiểm tra API Key hoạt động (không in key ra màn hình)
```powershell
.\.venv\Scripts\Activate.ps1
python -c "from optibot.config.settings import load_settings; s = load_settings(); print('API_KEY loaded:', bool(s.api_key), 'length:', len(s.api_key))"
```
Kết quả mong đợi: `API_KEY loaded: True length: 39` (độ dài có thể khác nhẹ).

---

## B. Khởi tạo Gemini File Search Store & Kiểm thử Chatbot

### 1. Chạy đồng bộ lần đầu để tạo Store và upload Markdown qua API
Để kiểm thử nhanh lần đầu với 40 bài viết (hoặc bỏ `--max-articles` để đồng bộ toàn bộ ~399 bài viết):

```powershell
# Đồng bộ toàn bộ bài viết hợp lệ (~399 bài viết từ support.optisigns.com)
python main.py
```

Hoặc kiểm thử nhanh trước với 35 bài viết:
```powershell
python main.py --max-articles 35
```

> **Lưu ý:** Để câu hỏi `"How do I add a YouTube video?"` có đúng bài hướng dẫn `How to Use YouTube with OptiSigns`, hãy chạy đồng bộ toàn bộ (`python main.py` với `MAX_ARTICLES=0`).

### 2. Kiểm tra Store ID và dữ liệu đã upload
Sau khi chạy thành công:
```powershell
Get-Content logs\last_summary.txt
Get-Content state\sync_state.json | Select-Object -First 25
```
Bạn sẽ thấy dòng `Store ID: fileSearchStores/...`. Copy giá trị này nếu muốn cố định vào `GEMINI_STORE_ID` trong `.env` và GitHub Repository Variables.

### 3. Chạy kiểm thử chatbot (Sanity Check)
```powershell
python main.py --sanity-check
```
Lệnh này sẽ hỏi 2 câu:
1. `"How do I add a YouTube video?"` (kiểm tra độ chính xác và trích dẫn `Article URL:`).
2. `"What is the private Wi-Fi password for OptiSigns headquarters?"` (kiểm tra chống bịa đặt / hallucination).

Kết quả chi tiết được lưu tại `logs\sanity_check.json`. Bạn cũng có thể hỏi câu bất kỳ:
```powershell
python main.py --ask "How do I add a YouTube video?"
```

---

## C. Thiết lập GitHub Repository, Secrets và Daily Workflow

### 1. Xác nhận tài khoản & Repository Public
- Đảm bảo repository có chế độ **Public** để GitHub Actions miễn phí không giới hạn phút chạy.
- Tên repository phải ngắn, khó đoán và **không** chứa các từ `optisigns`, `optibot`, `fullstack-intern`, `take-home-test` (ví dụ: `q7m4n2x`, `nimbus-47`, `r8v2-lab`).

### 2. Thêm GitHub Secret `GEMINI_API_KEY`
1. Mở trang GitHub Repository của bạn.
2. Chọn tab **Settings** → menu bên trái **Secrets and variables** → **Actions**.
3. Trong tab **Secrets**, nhấn **New repository secret**.
4. Nhập chính xác:
   - **Name:** `GEMINI_API_KEY`
   - **Secret:** dán Gemini API key của bạn.
5. Nhấn **Add secret**.

*(Hoặc chạy nhanh bằng GitHub CLI đã đăng nhập, nhập key từ prompt ẩn — không lưu vào history)*:
```powershell
gh secret set GEMINI_API_KEY
```

*(Tùy chọn — khuyên dùng)* Thêm Repository Variable `GEMINI_STORE_ID` tại **Settings → Secrets and variables → Actions → Variables** để workflow luôn tái sử dụng đúng Store đã tạo ở bước B (ngoài ra `automation-state` branch cũng tự lưu `store_id`).

### 3. Kiểm tra và chạy thử Daily Workflow thủ công
1. Vào tab **Actions** trên GitHub repository.
2. Chọn workflow **OptiBot Daily Knowledge Sync** ở cột bên trái.
3. Nhấn **Run workflow** → chọn branch `main` → giữ `max_articles` là `0` (hoặc nhập số để test) → nhấn **Run workflow**.
4. Đợi workflow hoàn tất (màu xanh lá ✓).
5. Nhấn vào lần chạy đó để xem:
   - **Summary:** hiển thị ngay bảng `OPTIBOT DAILY JOB SUMMARY`.
   - **Artifacts:** kéo xuống mục **Artifacts** ở cuối trang → tải `optibot-daily-logs-<run_number>` để xem file log đầy đủ và `last_summary.json`.
6. Kiểm tra branch `automation-state` trên GitHub để xác nhận file `state/sync_state.json` đã được tự động commit (chỉ chứa metadata/hash, không chứa API key).

### 4. Lịch chạy tự động
- Cron hiện tại: `17 1 * * *` (**01:17 UTC** = **08:17 sáng giờ Việt Nam, UTC+7**).
- Lưu ý: GitHub Actions có thể kích hoạt chậm vài phút so với lịch cron tùy tải hệ thống của GitHub.

---

## D. Chụp Screenshot Google AI Studio (Bắt buộc)

1. Mở https://aistudio.google.com/ và chọn **Chat** (Prompt mới).
2. Chọn model miễn phí hỗ trợ File Search (khuyên dùng **Gemini 3.5 Flash-Lite** hoặc **Gemini 2.5 Flash** — cả hai đều tuân thủ tốt giới hạn tối đa 5 bullet points và trích dẫn URL).
3. Mở ô **System instructions** và dán **chính xác nguyên văn** đoạn sau (không sửa bất kỳ ký tự nào):

```text
You are OptiBot, the customer-support bot for OptiSigns.com.

• Tone: helpful, factual, concise.

• Only answer using the uploaded docs.

• Max 5 bullet points; else link to the doc.

• Cite up to 3 "Article URL:" lines per reply.
```

4. Kết nối File Search Store:
   - Trong panel **Tools** bên phải của Google AI Studio, bật **File Search** và chọn File Search Store đã được script Python tạo qua API (tìm đúng `Store ID` / `display_name: optibot-kb`).
   - *Lưu ý:* Không kéo-thả upload thủ công file Markdown trên UI để thay thế việc upload qua API. Nếu phiên bản UI AI Studio tại thời điểm bạn mở chưa hiển thị nút chọn Store đã tạo qua API, hãy mở tab/ứng dụng kết nối API hoặc sử dụng chế độ code/app trong AI Studio trỏ đúng `file_search_store_names: ["<Store ID của bạn>"]`, đồng thời chụp kèm terminal kết quả `python main.py --sanity-check` nếu cần đối chiếu.
5. Nhập câu hỏi kiểm thử chính xác:
   ```text
   How do I add a YouTube video?
   ```
6. Xác minh câu trả lời hiển thị:
   - Hướng dẫn chính xác dựa trên bài `How to Use YouTube with OptiSigns`.
   - Tối đa 5 bullet points.
   - Có dòng trích dẫn `Article URL: https://support.optisigns.com/...` hợp lệ.
7. Chụp ảnh màn hình rõ nét (thấy giao diện AI Studio, câu hỏi, câu trả lời và URL trích dẫn).
8. Lưu file ảnh vào đúng đường dẫn trong repository:
   ```text
   docs\screenshots\assistant-youtube-sanity-check.png
   ```
9. Commit và push ảnh lên repository (đảm bảo ảnh **không** để lộ API key).

---

## E. Xử lý sự cố (Troubleshooting)

| Sự cố | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `Authentication failed (401/403)` / `API_KEY_INVALID` | API key sai, bị thu hồi hoặc chưa đặt trong `.env` | Tạo key mới trên AI Studio, cập nhật `.env` hoặc GitHub Secret `GEMINI_API_KEY`. |
| `429 RESOURCE_EXHAUSTED` / Quota exceeded | Vượt giới hạn RPM/RPD của Free Tier khi upload nhiều file | Đợi 1–2 phút (nếu vượt RPM) hoặc chạy lại sau khi quota reset; các file đã upload trước đó đã được lưu checkpoint vào `state/sync_state.json` nên sẽ tự động skip ở lần chạy tiếp theo. |
| `File Search Store not found (404)` | `GEMINI_STORE_ID` sai hoặc Store đã bị xóa | Xóa giá trị cũ của `GEMINI_STORE_ID` và reset `store_id` trong `state/sync_state.json` thành `null` để script tạo Store mới. |
| `Missing required GitHub Secret: GEMINI_API_KEY` | Chưa tạo Secret đúng tên trên GitHub | Vào **Settings → Secrets and variables → Actions** và tạo secret tên chính xác là `GEMINI_API_KEY`. |
| Docker lỗi `open //./pipe/dockerDesktopLinuxEngine` | Docker Desktop trên Windows chưa được khởi động | Mở ứng dụng **Docker Desktop** từ Start Menu, đợi biểu tượng chuyển sang trạng thái **Engine running**, sau đó chạy lại lệnh `docker build` / `docker run`. |
| `Docker build failed` | Mạng không ổn định khi kéo image Python/pip | Chạy lại `docker build --no-cache -t kb-sync:local .` khi mạng ổn định. |
| Push conflict trên branch `automation-state` | Hai job chạy gần nhau hoặc sửa tay branch state | Workflow đã có `concurrency` và tự retry 3 lần; nếu vẫn kẹt, kiểm tra tab Actions đảm bảo không có job song song rồi chạy lại `workflow_dispatch`. |

---

## F. Các lệnh chạy Local nhanh

### Windows PowerShell
```powershell
# 1. Tạo và kích hoạt môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 2. Chỉ scrape & chuyển đổi Markdown
python main.py --scrape-only

# 3. Chạy full Daily Job (cần API_KEY trong .env)
python main.py

# 4. Chạy bộ kiểm thử Pytest + coverage
pytest -v --cov=src/optibot --cov-report=term-missing

# 5. Build và chạy Docker (cần Docker Desktop đang bật)
docker build -t kb-sync:local .
docker run --rm -e API_KEY="YOUR_KEY" kb-sync:local
```

### Linux / macOS (Bash)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

python main.py --scrape-only
python main.py
pytest -v --cov=src/optibot --cov-report=term-missing

docker build -t kb-sync:local .
docker run --rm -e API_KEY="$API_KEY" kb-sync:local
```
