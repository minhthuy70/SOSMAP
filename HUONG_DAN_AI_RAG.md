# HƯỚNG DẪN HỆ THỐNG TRỢ LÝ AI KHẨN CẤP SOSMAP (MULTIMODAL RAG)

Hệ thống AI của **SOSMAP** được xây dựng theo kiến trúc tương tự `ai-coding-tutor` gồm:
- **Frontend tích hợp trực tiếp** vào SOSMAP ([index.html](index.html), [ai-assistant.css](ai-assistant.css), [ai-engine.js](ai-engine.js), [ai-assistant.js](ai-assistant.js), [config.js](config.js)).
- **Kho 72 tài liệu PDF chính thống** (`data/01_original_documents/`, 2.344 trang, 211,42 MB — gồm 26 tài liệu Tiếng Việt của Bộ Y tế/115/HCDC/Chính phủ/PCTT/Hội Chữ thập đỏ và 46 tài liệu Tiếng Anh của FEMA/Ready.gov/USFA/WHO/IFRC).
- **Pipeline Tiền xử lý, Chunking & Dual-Collection ChromaDB** (`scripts/preprocessing/`, `scripts/chunking/`, `src/embedding/`, `src/vector_store/`, `scripts/ingestion/`) tạo **4.120 chunks** và **6.075 vector records** (`sosmap_text` 1024-dim + `sosmap_protocols` 768-dim) tại `data/09_chromadb/`.
- **Backend FastAPI Multimodal RAG** (`ai_backend/`) hỗ trợ:
  - `/api/health`: Kiểm tra trạng thái & thống kê vector DB
  - `/api/tutor/chat`: Hỏi đáp RAG có trích dẫn nguồn tài liệu chính thống
  - `/api/tutor/multimodal-chat`: Đính kèm đồng thời ảnh hiện trường (Vision OCR) & file tài liệu (`.pdf`, `.txt`, `.md`, `.csv`, `.json`, `.docx`)
  - `/api/knowledge/stats`, `/api/knowledge/catalog`, `/api/knowledge/upload-curriculum`: Quản lý & nạp thêm PDF chính thống vào ChromaDB

## Khởi chạy nhanh trên Windows
1. Sao chép `.env.example` thành `.env` và điền `GEMINI_API_KEY` (nếu bỏ trống, hệ thống vẫn chạy tốt ở chế độ **RAG-Grounded Official Fallback** trích xuất trực tiếp từ ChromaDB).
2. Chạy file **`start_ai_dev.bat`** (hoặc `.\start_ai_dev.ps1`):
   - **Frontend SOSMAP + Trợ lý AI:** `http://localhost:5500`
   - **AI Backend Swagger Docs:** `http://localhost:8000/docs`

## Chạy kiểm thử tự động
```bash
node tests/ai-frontend.test.js
py -3.11 -m pytest tests/test_sosmap_ai_rag.py -v
py -3.11 scripts/evaluation/evaluate_retrieval.py
```
