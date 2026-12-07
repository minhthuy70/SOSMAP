# HƯỚNG DẪN CHẠY PIPELINE KAGGLE MINERU & EMBEDDING CHO SOSMAP RAG

Tài liệu này hướng dẫn từng bước thực thi đầy đủ pipeline RAG Multimodal theo đúng kiến trúc của dự án tham chiếu (`ai-coding-tutor`), gồm **8 giai đoạn**:

```
72 PDF chính thống (data/01_original_documents/)
   └─▶ GĐ 1: Kaggle 2×T4 MinerU Parsing (notebooks/MinerU_Kaggle_2GPU_SOSMAP.ipynb)
          └─▶ GĐ 2: Clean Markdown + QA Scorecard (scripts/preprocessing/)
                 └─▶ GĐ 3: Contextual & Image Chunking (scripts/chunking/)
                        └─▶ GĐ 4: Kaggle GPU Dual-Model Embedding (notebooks/Kaggle_Embedding_Pipeline_GPU.ipynb)
                               └─▶ GĐ 5: Offline ChromaDB Ingestion (scripts/ingestion/)
                                      └─▶ GĐ 6: FastAPI ai_backend (/api/tutor/*, /api/knowledge/*, /static/mineru)
```

---

## Bước 1 — Parse 72 PDF bằng MinerU trên Kaggle 2×T4 GPU

1. Nén hoặc upload thư mục `data/01_original_documents/` lên Kaggle làm **Kaggle Dataset** (ví dụ: `sosmap-official-pdfs`).
2. Tạo một Kaggle Notebook mới, bật **Accelerator = GPU T4 × 2** và bật **Internet = On**, sau đó upload hoặc import file:
   - [`notebooks/MinerU_Kaggle_2GPU_SOSMAP.ipynb`](notebooks/MinerU_Kaggle_2GPU_SOSMAP.ipynb)
3. Gắn Kaggle Dataset `sosmap-official-pdfs` ở mục **Add Input**, rồi bấm **Run All**.
4. Notebook sẽ tự động chia hàng đợi cho 2 GPU T4, lưu kết quả từng PDF (`.md`, `images/`, `_SUCCESS.json`, `structured_content.json`) và đóng gói thành `/kaggle/working/mineru_rag_output.zip`.
5. Tải `mineru_rag_output.zip` về máy và giải nén vào:
   ```powershell
   Expand-Archive -Path "$env:USERPROFILE\Downloads\mineru_rag_output.zip" -DestinationPath "data/03_parser_outputs/mineru" -Force
   ```

> **Mẹo chạy thử cục bộ (không cần Kaggle):** Nếu chỉ muốn kiểm thử luồng trên vài PDF bằng PyMuPDF fallback hoặc `magic-pdf`:
> ```powershell
> py -3.11 scripts/preprocessing/run_mineru_batch.py --limit 3
> ```

---

## Bước 2 — Làm sạch Markdown & Kiểm định QA

Chạy 2 lệnh sau ngay trên máy local:

```powershell
py -3.11 scripts/preprocessing/clean_markdown.py --execute
py -3.11 scripts/preprocessing/validate_cleaning.py
```

Kết quả đầu ra:
- Thư mục Markdown sạch: `data/06_rag_dataset/cleaned/<category>/<stem>.md`
- Báo cáo kiểm định 9 tiêu chí: `reports/data_cleaning_scorecard.csv` & `reports/data_cleaning_summary.json`

---

## Bước 3 — Chunking Ngữ cảnh & Hình ảnh MinerU

```powershell
py -3.11 scripts/chunking/chunking_engine.py
py -3.11 scripts/chunking/build_image_chunks.py
```

Kết quả đầu ra:
- `data/06_rag_dataset/chunks/all_chunks.json` (chunk văn bản & bảng biểu chuẩn `tiktoken cl100k_base`, ≤ 750 tokens, gắn nhãn `category`, `language`, `content_type`)
- `data/06_rag_dataset/chunks/image_chunks.json` (caption ảnh sơ cứu/thoát hiểm trỏ về `/static/mineru/...`)

---

## Bước 4 — Chạy Dual-Model Embedding trên Kaggle GPU

1. Upload `data/06_rag_dataset/chunks/all_chunks.json` và `data/06_rag_dataset/chunks/image_chunks.json` lên Kaggle làm Dataset (ví dụ: `sosmap-rag-chunks`).
2. Upload [`notebooks/Kaggle_Embedding_Pipeline_GPU.ipynb`](notebooks/Kaggle_Embedding_Pipeline_GPU.ipynb) lên Kaggle (chọn **GPU T4** + **Internet = On**), Add Input `sosmap-rag-chunks` rồi **Run All**:
   - `Modality.TEXT` → `Qwen/Qwen3-Embedding-0.6B` (`1024-dim`, Last-Token Pooling)
   - `Modality.PROTOCOL` (`02_pccc_cuu_nan_cuu_ho`, `05_luat_quy_chuan_vietnam`, `protocol`, `regulation`, `checklist`) → `intfloat/multilingual-e5-base` (`768-dim`, tiền tố `"passage: "`)
   - `book_images` (tùy chọn khi có `image_chunks.json`) → `Qwen/Qwen3-Embedding-0.6B` (`1024-dim`)
3. Tải file `/kaggle/working/sosmap_embeddings_bundle.tar.gz` về máy và giải nén vào `data/08_rag_dataset/`:
   ```powershell
   New-Item -ItemType Directory -Force -Path data/08_rag_dataset | Out-Null
   tar -xzf "$env:USERPROFILE\Downloads\sosmap_embeddings_bundle.tar.gz" -C data/08_rag_dataset
   ```

---

## Bước 5 — Nạp Vector Offline vào ChromaDB & Kiểm định

```powershell
py -3.11 scripts/ingestion/ingest_to_chromadb.py
py -3.11 scripts/ingestion/ingest_images_to_chromadb.py
```

Ba collections được tạo tại `data/09_chromadb/`:
- `qwen3_text` (`1024-dim`)
- `e5_protocols` (`768-dim`)
- `book_images` (`1024-dim`)

---

## Bước 6 — Khởi chạy & Kiểm thử

```powershell
node tests/ai-frontend.test.js
py -3.11 -m pytest tests/test_sosmap_*.py -v
.\start_ai_dev.ps1
```
