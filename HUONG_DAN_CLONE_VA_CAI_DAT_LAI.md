# HƯỚNG DẪN CLONE VÀ KHÔI PHỤC TOÀN BỘ DỰ ÁN SOSMAP + AI RAG

Tài liệu này giúp bạn **xóa dự án trên máy local** và khi cần chỉ việc **clone từ GitHub về là chạy lại y hệt hiện tại** (bao gồm Frontend, Backend Node.js, Backend AI Multimodal RAG, 72 PDF chính thống, 4.120 chunks, ChromaDB 6.075 vectors và dữ liệu GIS).

---

## 1. Yêu cầu phần mềm trên máy mới
- **Git** (https://git-scm.com/)
- **Python 3.11** (khuyên dùng `py -3.11` trên Windows)
- **Node.js 18+ / 20+ LTS** (kèm `npm`)
- *(Tùy chọn)* **Docker Desktop** nếu muốn chạy trọn cụm `postgres + redis + backend + ai_backend`

---

## 2. Clone mã nguồn & toàn bộ dữ liệu từ GitHub
```bash
git clone https://github.com/minhthuy70/SOSMAP.git
cd SOSMAP
```
> **Lưu ý nếu bạn đã chuyển repo sang Private:** Khi chạy `git clone`, Git sẽ yêu cầu đăng nhập tài khoản GitHub (`minhthuy70`) hoặc nhập Personal Access Token (PAT).

---

## 3. Cài đặt lại các thư viện (Phần số 2 — không push lên Git)
Các thư viện (`backend/node_modules/`, cache Python `__pycache__/`, `.pytest_cache/`) được `.gitignore` bỏ qua để repo gọn nhẹ và cài lại nhanh chóng:

### 3.1. Cài đặt thư viện Node.js Backend
```bash
cd backend
npm install
cd ..
```

### 3.2. Cài đặt thư viện Python cho AI Multimodal RAG (`ai_backend`)
```powershell
py -3.11 -m pip install -r ai_backend/requirements.txt
```
*(Nếu dùng Linux/macOS hoặc virtualenv: `python3.11 -m venv .venv` rồi kích hoạt `.venv` và chạy `pip install -r ai_backend/requirements.txt`.)*

---

## 4. Thiết lập cấu hình môi trường (`.env`)
1. Sao chép các file mẫu thành `.env`:
   ```powershell
   Copy-Item .env.example .env
   Copy-Item backend/.env.example backend/.env
   ```
2. Mở `.env` ở thư mục gốc và điền `GEMINI_API_KEY` (nếu muốn AI sinh câu trả lời bằng Gemini và Vision OCR ảnh hiện trường).
   - Nếu **chưa điền** `GEMINI_API_KEY`, hệ thống vẫn hoạt động bình thường ở chế độ **RAG-Grounded Official Fallback** (truy xuất trực tiếp từ 6.075 vector chính thống trong `data/09_chromadb/`).
3. Nếu chạy thêm **Node.js Backend** (cổng `3000`), cấu hình thông số PostgreSQL/JWT trong `backend/.env` theo hướng dẫn chi tiết trong `SETUP.md`.

---

## 5. Khôi phục dữ liệu GIS SQL (nếu cần import vào PostgreSQL / MySQL / SQL Server)
Các file `.sql` lớn (~150 MB) đã được lưu sẵn ở dạng nén `.zip` ngay trong repo:
- `postgresql/gis/postgresql_ImportData_gis.sql.zip`
- `mysql/gis/mysql_ImportData_gis.sql.zip`
- `sqlserver/gis/mssql_ImportData_gis.sql.zip`

Nếu muốn dùng bản `.sql` đầy đủ, chỉ cần giải nén các file `.zip` ngay tại thư mục tương ứng:
```powershell
Expand-Archive -Path postgresql/gis/postgresql_ImportData_gis.sql.zip -DestinationPath postgresql/gis -Force
Expand-Archive -Path mysql/gis/mysql_ImportData_gis.sql.zip -DestinationPath mysql/gis -Force
Expand-Archive -Path sqlserver/gis/mssql_ImportData_gis.sql.zip -DestinationPath sqlserver/gis -Force
```

---

## 6. Khởi chạy hệ thống như hiện tại

### Cách 1: Khởi chạy nhanh Frontend + AI RAG (1-Click trên Windows)
Nhấp đúp **`start_ai_dev.bat`** hoặc chạy:
```powershell
.\start_ai_dev.ps1
```
- **Giao diện SOSMAP + Trợ lý AI:** http://localhost:5500
- **AI RAG Backend API & Swagger:** http://localhost:8000/docs

### Cách 2: Chạy thêm Node.js Backend API (cổng 3000)
```bash
cd backend
# Tạo database PostgreSQL & chạy schema/migration (xem SETUP.md), sau đó:
npm start
```

### Cách 3: Chạy trọn gói bằng Docker Compose
```bash
docker compose up -d --build
```

---

## 7. Kiểm tra lại toàn bộ sau khi clone
Cài thêm `pytest` nếu máy mới chưa có (`py -3.11 -m pip install pytest`), rồi chạy 3 lệnh kiểm thử sau để xác nhận hệ thống hoạt động 100%:
```powershell
node tests/ai-frontend.test.js
py -3.11 -m pytest tests/test_sosmap_ai_rag.py -v
py -3.11 scripts/evaluation/evaluate_retrieval.py
```

*(Trong trường hợp cần tạo lại toàn bộ ChromaDB từ 72 file PDF gốc trong `data/01_original_documents/`:)*
```powershell
py -3.11 scripts/preprocessing/extract_and_clean_pdfs.py
py -3.11 scripts/chunking/chunk_documents.py
py -3.11 scripts/ingestion/ingest_to_chromadb.py
```
