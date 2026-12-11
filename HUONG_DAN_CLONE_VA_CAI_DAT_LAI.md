# HƯỚNG DẪN CLONE VÀ KHÔI PHỤC TOÀN BỘ DỰ ÁN SOSMAP + AI RAG

Tài liệu này giúp bạn **xóa dự án trên máy local** và khi cần chỉ việc **clone từ GitHub về là chạy lại được ngay** (bao gồm Frontend, Backend Node.js, Backend AI Multimodal RAG, **572 PDF chính thống**, notebooks Kaggle MinerU/Embedding, toàn bộ pipeline `scripts/` + `src/`, dữ liệu GIS nén và bộ test).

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
> **Lưu ý nếu repo ở chế độ Private:** Khi chạy `git clone`, Git sẽ yêu cầu đăng nhập tài khoản GitHub (`minhthuy70`) hoặc nhập Personal Access Token (PAT).

---

## 3. Cài đặt lại các thư viện
Các thư viện (`backend/node_modules/`, cache Python `__pycache__/`, `.pytest_cache/`) được `.gitignore` bỏ qua để repo gọn nhẹ và cài lại nhanh chóng:

### 3.1. Cài đặt thư viện Node.js Backend
```bash
cd backend
npm install
cd ..
```

### 3.2. Cài đặt thư viện Python cho AI Multimodal RAG (`ai_backend` + pipeline `src/`)
```powershell
py -3.11 -m pip install -r ai_backend/requirements.txt
```

---

## 4. Thiết lập cấu hình môi trường (`.env`)
1. Sao chép các file mẫu thành `.env`:
   ```powershell
   Copy-Item .env.example .env
   Copy-Item backend/.env.example backend/.env
   ```
2. Mở `.env` ở thư mục gốc và điền `GEMINI_API_KEY` (nếu muốn AI sinh câu trả lời bằng Gemini và Vision OCR ảnh hiện trường).
   - Nếu **chưa điền** `GEMINI_API_KEY`, hệ thống vẫn chạy ổn định ở chế độ **RAG-Grounded Official Fallback** (truy xuất trực tiếp từ ChromaDB).
3. Nếu chạy thêm **Node.js Backend** (cổng `3000`), cấu hình PostgreSQL/JWT trong `backend/.env` theo `SETUP.md`.

---

## 5. Kho Vector ChromaDB (Khôi phục Offline 1 lệnh & Tùy chọn chạy lại trên Kaggle)
Repository đã **lưu sẵn đầy đủ dữ liệu sau khi xử lý trên Kaggle GPU**:
- `data/03_parser_outputs/mineru/`: Kết quả parse MinerU 2×T4 cho toàn bộ **572** tài liệu + hình ảnh minh họa (`/static/mineru`)
- `data/06_rag_dataset/chunks/`: `all_chunks.json` (**26.296** chunks) + `image_chunks.json` (**9.141** image chunks)
- `data/08_rag_dataset/embeddings/`: Toàn bộ **35.437** vector Qwen3 (1024-dim) & Multilingual E5 (768-dim) chia shard gọn dưới 75 MB/tệp
- `data/09_chromadb/`: Bỏ qua trên Git vì `chroma.sqlite3` (~345 MB) vượt giới hạn 100 MB của GitHub. Sau khi clone, chạy **1 lệnh offline** dưới đây (~3–4 phút, không cần GPU hay tải model) để nạp lại toàn bộ 35.437 vector vào ChromaDB:
  ```powershell
  py -3.11 scripts/ingestion/ingest_to_chromadb.py --reset
  ```

👉 Nếu sau này bạn bổ sung PDF mới và muốn chạy lại toàn bộ pipeline trên Kaggle GPU, xem **[HUONG_DAN_CHAY_KAGGLE_MINERU_RAG.md](HUONG_DAN_CHAY_KAGGLE_MINERU_RAG.md)**.

---

## 6. Khởi chạy hệ thống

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
npm start
```

### Cách 3: Chạy trọn gói bằng Docker Compose
```bash
docker compose up -d --build
```

---

## 7. Kiểm tra lại toàn bộ sau khi clone
```powershell
node tests/ai-frontend.test.js
py -3.11 -m pytest tests -v
py -3.11 scripts/evaluation/evaluate_rag_retrieval.py
```
