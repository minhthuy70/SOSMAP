# -*- coding: utf-8 -*-
"""
RAG Retrieval & Post-Embedding Quality Evaluation Script cho SOSMAP Emergency AI.
Kiểm tra:
  1. Chất lượng vector embeddings trên ổ đĩa (số lượng, dimension, 0 NaN/Inf, L2 norm, 0 trùng ID).
  2. Hiệu năng truy hồi thực tế (Hit@1, Hit@4, MRR@4, Category Accuracy@1, Avg Latency)
     qua 20 câu hỏi chuẩn song ngữ VI/EN bao phủ cả 5 nhóm tài liệu khẩn cấp & tìm kiếm ảnh.
Xuất báo cáo chi tiết ra `reports/rag_evaluation_report.json`.
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parents[2]
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.rag_service import rag_service

EVAL_BENCHMARK: List[Dict[str, Any]] = [
    {
        "id": "Q01",
        "query": "Cách sơ cứu người bị đuối nước đúng chuẩn Bộ Y tế",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["đuối nước", "thở", "ép tim"],
    },
    {
        "id": "Q02",
        "query": "Quy trình sơ cứu nạn nhân bị điện giật an toàn",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["điện", "nguồn điện", "cách điện"],
    },
    {
        "id": "Q03",
        "query": "Xử trí gãy xương kín và cách cố định nẹp ban đầu",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["gãy xương", "cố định", "nẹp"],
    },
    {
        "id": "Q04",
        "query": "Cách băng ép cầm máu vết thương chảy máu nhiều",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["chảy máu", "băng", "cầm máu"],
    },
    {
        "id": "Q05",
        "query": "Hướng dẫn chẩn đoán và xử trí ngộ độc cấp tại bệnh viện",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["ngộ độc", "chống độc"],
    },
    {
        "id": "Q06",
        "query": "Tiêu chuẩn huấn luyện sơ cứu cấp cứu tại nơi làm việc theo Bộ Y tế 636",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["sơ cứu", "nơi làm việc"],
    },
    {
        "id": "Q07",
        "query": "Sơ cứu chấn thương bàn tay và ngón tay bị đứt lìa",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["bàn tay", "sơ cứu"],
    },
    {
        "id": "Q08",
        "query": "Xử trí cấp cứu ban đầu khi bị tai nạn thương tích ở trẻ em học sinh",
        "language": "vi",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["sơ cấp cứu", "trẻ", "nạn nhân"],
    },
    {
        "id": "Q09",
        "query": "Luật phòng cháy chữa cháy và cứu nạn cứu hộ số 55 thoát nạn khi cháy",
        "language": "vi",
        "expected_categories": ["05_luat_quy_chuan_vietnam", "02_pccc_cuu_nan_cuu_ho"],
        "expected_keywords": ["cháy", "cứu nạn", "thoát"],
    },
    {
        "id": "Q10",
        "query": "Home fire safety escape plan and smoke alarm maintenance",
        "language": "en",
        "expected_categories": ["02_pccc_cuu_nan_cuu_ho"],
        "expected_keywords": ["fire", "smoke", "alarm"],
    },
    {
        "id": "Q11",
        "query": "Lithium-ion battery fire safety and overheating precautions",
        "language": "en",
        "expected_categories": ["02_pccc_cuu_nan_cuu_ho"],
        "expected_keywords": ["battery", "lithium", "fire"],
    },
    {
        "id": "Q12",
        "query": "Wildfire evacuation checklist and defensible space safety",
        "language": "en",
        "expected_categories": ["02_pccc_cuu_nan_cuu_ho"],
        "expected_keywords": ["wildfire", "evacu"],
    },
    {
        "id": "Q13",
        "query": "Quy định phòng chống thiên tai bão ngập lụt và sơ tán khẩn cấp",
        "language": "vi",
        "expected_categories": ["01_phong_chong_thien_tai"],
        "expected_keywords": ["thiên tai", "bão", "lụt"],
    },
    {
        "id": "Q14",
        "query": "Luật phòng thủ dân sự và chỉ đạo ứng phó sự cố thảm họa",
        "language": "vi",
        "expected_categories": ["05_luat_quy_chuan_vietnam", "01_phong_chong_thien_tai"],
        "expected_keywords": ["phòng thủ dân sự", "thiên tai"],
    },
    {
        "id": "Q15",
        "query": "Flood safety readiness and avoiding floodwater driving hazards",
        "language": "en",
        "expected_categories": ["01_phong_chong_thien_tai"],
        "expected_keywords": ["flood", "water"],
    },
    {
        "id": "Q16",
        "query": "Earthquake Drop Cover and Hold On emergency guidance",
        "language": "en",
        "expected_categories": ["01_phong_chong_thien_tai"],
        "expected_keywords": ["earthquake", "cover", "drop"],
    },
    {
        "id": "Q17",
        "query": "Luật trật tự an toàn giao thông đường bộ và xử lý tai nạn giao thông",
        "language": "vi",
        "expected_categories": ["04_an_toan_giao_thong", "05_luat_quy_chuan_vietnam"],
        "expected_keywords": ["giao thông", "tai nạn"],
    },
    {
        "id": "Q18",
        "query": "Thông tư Bộ Giao thông vận tải cứu nạn giao thông đường bộ",
        "language": "vi",
        "expected_categories": ["04_an_toan_giao_thong"],
        "expected_keywords": ["giao thông", "đường"],
    },
    {
        "id": "Q19",
        "query": "WHO guideline on prevention of drowning and water safety interventions",
        "language": "en",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["drowning", "water"],
    },
    {
        "id": "Q20",
        "query": "IFRC First Aid Vision and resuscitation community training",
        "language": "en",
        "expected_categories": ["03_so_cap_cuu_y_te"],
        "expected_keywords": ["first aid"],
    },
]


def audit_jsonl_embeddings() -> Dict[str, Any]:
    specs = [
        ("qwen3_text", ROOT_DIR / "data/08_rag_dataset/embeddings/qwen3_text/qwen3_text_vectors.jsonl", 1024),
        ("e5_protocols", ROOT_DIR / "data/08_rag_dataset/embeddings/e5_protocols/e5_protocols_vectors.jsonl", 768),
        ("book_images", ROOT_DIR / "data/08_rag_dataset/embeddings/book_images/book_images_vectors.jsonl", 1024),
    ]
    report: Dict[str, Any] = {}
    seen_text_ids = set()
    collisions = 0

    for name, path, expected_dim in specs:
        shards = sorted(path.parent.glob(f"{path.stem}_part*.jsonl")) if path.parent.exists() else []
        vector_files = shards if shards else ([path] if path.exists() else [])
        if not vector_files:
            report[name] = {"status": "missing"}
            continue
        count = 0
        dim_err = 0
        nan_err = 0
        l2_err = 0
        for vf in vector_files:
            with vf.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    count += 1
                    cid = rec.get("chunk_id", "")
                    if name in ("qwen3_text", "e5_protocols"):
                        if cid in seen_text_ids:
                            collisions += 1
                        seen_text_ids.add(cid)
                    vec = rec.get("vector") or []
                    if len(vec) != expected_dim:
                        dim_err += 1
                    if any(math.isnan(v) or math.isinf(v) for v in vec):
                        nan_err += 1
                    norm = math.sqrt(sum(v * v for v in vec))
                    if abs(norm - 1.0) > 5e-3:
                        l2_err += 1
        report[name] = {
            "count": count,
            "expected_dim": expected_dim,
            "dim_errors": dim_err,
            "nan_errors": nan_err,
            "l2_errors": l2_err,
            "passed": dim_err == 0 and nan_err == 0 and l2_err == 0 and count > 0,
        }
    report["text_id_collisions"] = collisions
    return report


def run_evaluation() -> Dict[str, Any]:
    vector_audit = audit_jsonl_embeddings()
    hit1 = 0
    hit4 = 0
    mrr_sum = 0.0
    cat_top1_ok = 0
    latencies_ms: List[float] = []
    details: List[Dict[str, Any]] = []

    for case in EVAL_BENCHMARK:
        t0 = time.perf_counter()
        results = rag_service.search(case["query"], language=case["language"], top_k=4, k0=40)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        rel_rank = None
        for idx, res in enumerate(results, start=1):
            cat_ok = res.get("category") in case["expected_categories"]
            txt_l = (res.get("content") or "").lower()
            kw_ok = any(kw in txt_l for kw in case["expected_keywords"])
            if cat_ok and kw_ok:
                rel_rank = idx
                break

        if rel_rank == 1:
            hit1 += 1
        if rel_rank is not None and rel_rank <= 4:
            hit4 += 1
            mrr_sum += 1.0 / rel_rank
        if results and results[0].get("category") in case["expected_categories"]:
            cat_top1_ok += 1

        details.append(
            {
                "id": case["id"],
                "language": case["language"],
                "rel_rank": rel_rank,
                "top1_source": results[0].get("source") if results else None,
                "top1_category": results[0].get("category") if results else None,
                "latency_ms": round(elapsed_ms, 2),
            }
        )

    img_hits = rag_service.search_images("ép tim CPR sơ cứu ngừng tim", top_k=2)
    n = len(EVAL_BENCHMARK)
    summary = {
        "stats": rag_service.get_stats(),
        "vector_audit": vector_audit,
        "retrieval_metrics": {
            "queries": n,
            "hit_at_1": round(hit1 / n, 4),
            "hit_at_4": round(hit4 / n, 4),
            "mrr_at_4": round(mrr_sum / n, 4),
            "category_accuracy_at_1": round(cat_top1_ok / n, 4),
            "avg_latency_ms": round(sum(latencies_ms) / max(len(latencies_ms), 1), 2),
            "image_retrieval_probe_hits": len(img_hits),
        },
        "details": details,
    }

    out_path = ROOT_DIR / "reports" / "rag_evaluation_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary["retrieval_metrics"], ensure_ascii=False, indent=2))
    print("Report saved to:", out_path)
    return summary


if __name__ == "__main__":
    run_evaluation()
