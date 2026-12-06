# -*- coding: utf-8 -*-
"""
Retrieval Benchmark Evaluation across 10 Official Emergency Queries (5 VI + 5 EN)
against ChromaDB (data/09_chromadb/).
"""
import sys
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
AI_BACKEND_DIR = ROOT_DIR / "ai_backend"
for p in (str(ROOT_DIR), str(AI_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.rag_service import rag_service

BENCHMARK_QUERIES = [
    {"id": "Q01", "lang": "vi", "query": "Sơ cứu người bị đuối nước ngừng thở", "expected_cat": "03_so_cap_cuu_y_te"},
    {"id": "Q02", "lang": "vi", "query": "Xử trí ngộ độc thực phẩm và hóa chất cấp cứu", "expected_cat": "03_so_cap_cuu_y_te"},
    {"id": "Q03", "lang": "vi", "query": "Sơ cứu người bị điện giật và gãy xương", "expected_cat": "03_so_cap_cuu_y_te"},
    {"id": "Q04", "lang": "vi", "query": "Ứng phó bão ngập lụt và sạt lở đất", "expected_cat": "01_phong_chong_thien_tai"},
    {"id": "Q05", "lang": "vi", "query": "Quy định luật phòng cháy chữa cháy cứu nạn cứu hộ 55/2024", "expected_cat": "05_luat_quy_chuan_vietnam"},
    {"id": "Q06", "lang": "en", "query": "Home fire safety escape plan and smoke alarms", "expected_cat": "02_pccc_cuu_nan_cuu_ho"},
    {"id": "Q07", "lang": "en", "query": "Wildfire evacuation checklist and lithium battery safety", "expected_cat": "02_pccc_cuu_nan_cuu_ho"},
    {"id": "Q08", "lang": "en", "query": "Earthquake drop cover hold on preparedness guide", "expected_cat": "01_phong_chong_thien_tai"},
    {"id": "Q09", "lang": "en", "query": "Flood safety preparedness and emergency supply kit", "expected_cat": "01_phong_chong_thien_tai"},
    {"id": "Q10", "lang": "en", "query": "WHO drowning prevention guideline and first aid resuscitation", "expected_cat": "03_so_cap_cuu_y_te"},
]


def main():
    results = []
    hits_at_1 = 0
    hits_at_3 = 0
    for item in BENCHMARK_QUERIES:
        retrieved = rag_service.search(item["query"], language=item["lang"], top_k=3)
        cats = [r["category"] for r in retrieved]
        hit1 = bool(cats and cats[0] == item["expected_cat"])
        hit3 = item["expected_cat"] in cats
        if hit1:
            hits_at_1 += 1
        if hit3:
            hits_at_3 += 1
        results.append({
            "id": item["id"],
            "query": item["query"],
            "expected_category": item["expected_cat"],
            "hit_at_1": hit1,
            "hit_at_3": hit3,
            "top_sources": [{"source": r["source"], "category": r["category"], "score": r["similarity_score"]} for r in retrieved],
        })

    report = {
        "total_queries": len(BENCHMARK_QUERIES),
        "hit_at_1_rate": round(hits_at_1 / len(BENCHMARK_QUERIES), 3),
        "hit_at_3_rate": round(hits_at_3 / len(BENCHMARK_QUERIES), 3),
        "details": results,
    }
    out_path = ROOT_DIR / "data" / "06_rag_dataset" / "manifests" / "retrieval_eval_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Retrieval Eval: Hit@1={report['hit_at_1_rate']*100:.1f}%, Hit@3={report['hit_at_3_rate']*100:.1f}%")


if __name__ == "__main__":
    main()
