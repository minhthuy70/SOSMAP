# HƯỚNG DẪN CLONE VÀ KHÔI PHỤC TOÀN BỘ DỰ ÁN SOSMAP + AI RAG

Tài liệu này giúp bạn **xóa dự án trên máy local** và khi cần chỉ việc **clone từ GitHub về là chạy lại được ngay** (bao gồm Frontend, Backend Node.js, Backend AI Multimodal RAG, 72 PDF chính thống, notebooks Kaggle MinerU/Embedding, toàn bộ pipeline `scripts/` + `src/`, dữ liệu GIS nén và bộ test).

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

## 5. Tạo/Khôi phục Kho Vector ChromaDB (Kaggle MinerU + GPU Embedding Pipeline)
Repository chứa sẵn **72 PDF chính thống** (`data/01_original_documents/`) và trọn bộ code/notebook:
- `notebooks/MinerU_Kaggle_2GPU_SOSMAP.ipynb` (Parse 72 PDF trên Kaggle 2×T4 GPU)
- `scripts/preprocessing/` & `scripts/chunking/` (Làm sạch Markdown, kiểm định QA, chunking ngữ cảnh + image chunks)
- `notebooks/Kaggle_Embedding_Pipeline_GPU.ipynb` (Nhúng Dual-Model Qwen3 1024-dim + Multilingual E5 768-dim + `book_images` trên Kaggle GPU)
- `scripts/ingestion/` (Nạp offline JSONL vào ChromaDB `data/09_chromadb/`)

👉 Xem hướng dẫn chi tiết từng bước tại **[HUONG_DAN_CHAY_KAGGLE_MINERU_RAG.md](HUONG_DAN_CHAY_KAGGLE_MINERU_RAG.md)**.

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
py -3.11 -m pytest tests/test_sosmap_*.py -v
```
