FROM python:3.11-slim

WORKDIR /app

COPY ai_backend/requirements.txt /app/ai_backend/requirements.txt
RUN pip install --no-cache-dir -r /app/ai_backend/requirements.txt

COPY src /app/src
COPY ai_backend /app/ai_backend
COPY data/01_original_documents/catalog_authentic_documents.json /app/data/01_original_documents/catalog_authentic_documents.json
COPY data/03_parser_outputs/mineru /app/data/03_parser_outputs/mineru
COPY data/06_rag_dataset/chunks /app/data/06_rag_dataset/chunks
COPY data/09_chromadb /app/data/09_chromadb

ENV PYTHONPATH=/app:/app/ai_backend
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
