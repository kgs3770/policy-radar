#!/usr/bin/env python
"""Build PolicyRadar analytics artifacts from the SQLite database.

Outputs
-------
data/analytics/topic_models.json   TF-IDF + K-Means + MDS models for k = 8, 12, 16
data/analytics/trends.json         yearly/monthly keyword counts, rising & new terms
data/analytics/summary.json        headline numbers (used in README/tests)
data/etl_report.json (kept from ingest)
reports/policy_trend_report.md     auto-generated Markdown report

Also writes `Bill.tfidf_topic` (k=12 labels) and `BillSimilarity` (top-10 cosine
neighbours per bill) back into the database.

Usage:
    python scripts/build_analytics.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "policyradar.settings")
django.setup()

from django.conf import settings  # noqa: E402
from django.db import transaction  # noqa: E402

from radar import analytics  # noqa: E402
from radar.models import Bill, BillSimilarity  # noqa: E402
from radar.reporting import build_report_markdown  # noqa: E402
from radar.stats import clear_caches, get_dashboard_data  # noqa: E402

KS = [8, 12, 16]
DEFAULT_K = 12
SIM_TOP_N = 10
SIM_MIN_SCORE = 0.12


def log(msg: str) -> None:
    print(f"[analytics {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    t0 = time.time()
    out_dir = Path(settings.ANALYTICS_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    bills = list(
        Bill.objects.filter(analyzed=True)
        .order_by("bill_id")
        .values(
            "bill_id", "bill_no", "age", "title", "topic_label", "key_text",
            "summary_short", "summary_long", "field", "vote_year", "vote_month",
            "vote_date", "vote_total", "vote_yes", "vote_no", "vote_abstain",
            "vote_absent", "url",
        )
    )
    log(f"analyzed bills: {len(bills):,}")
    docs = analytics.build_documents(bills)
    bill_ids = [b["bill_id"] for b in bills]
    titles = [b["title"] for b in bills]

    log("fitting TF-IDF vectorizer ...")
    vectorizer, X = analytics.fit_tfidf(docs)
    analytics.set_vocabulary(vectorizer)
    log(f"  vocab={X.shape[1]:,}, docs={X.shape[0]:,}, nnz={X.nnz:,}")

    # ---------------- topic models (k = 8, 12, 16) ------------------------
    topic_models = {}
    default_labels = None
    for k in KS:
        log(f"K-Means + MDS topic model (k={k}) ...")
        res = analytics.topic_model_from_matrix(
            X, docs, k=k, bill_ids=bill_ids, titles=titles, method="kmeans"
        )
        model = res["model"]
        topic_models[str(k)] = model
        if k == DEFAULT_K:
            default_labels = res["labels"]
        log(f"  k={k} sizes={[t['size'] for t in model['topics']]}")

    (out_dir / "topic_models.json").write_text(
        json.dumps(topic_models, ensure_ascii=False), encoding="utf-8"
    )
    log("topic_models.json written")

    # update Bill.tfidf_topic with k=12 labels
    if default_labels is not None:
        with transaction.atomic():
            bull = []
            for bid, label in zip(bill_ids, default_labels):
                bull.append(Bill(bill_id=bid, tfidf_topic=int(label)))
            Bill.objects.bulk_update(bull, ["tfidf_topic"], batch_size=1000)
        log("Bill.tfidf_topic updated (k=12)")

    # ---------------- cosine similarity ----------------------------------
    log("computing top-10 cosine neighbours per bill ...")
    pairs = analytics.top_similar_pairs(X, bill_ids, top_n=SIM_TOP_N, min_score=SIM_MIN_SCORE)
    log(f"  pairs: {len(pairs):,}")
    with transaction.atomic():
        BillSimilarity.objects.all().delete()
        objs = [BillSimilarity(bill_id=a, similar_id=b, score=s) for a, b, s in pairs]
        BillSimilarity.objects.bulk_create(objs, batch_size=2000, ignore_conflicts=True)
    log(f"  BillSimilarity rows: {BillSimilarity.objects.count():,}")

    # network centrality = sum of outgoing top-10 cosine scores
    strength: dict[str, float] = {}
    for a, _b, s in pairs:
        strength[a] = strength.get(a, 0.0) + s
    with transaction.atomic():
        objs = [Bill(bill_id=bid, sim_strength=round(strength.get(bid, 0.0), 4)) for bid in bill_ids]
        Bill.objects.bulk_update(objs, ["sim_strength"], batch_size=1000)
    log("Bill.sim_strength updated")

    # ---------------- keyword trends -------------------------------------
    log("building keyword trends ...")
    metas = [
        {
            "bill_id": b["bill_id"],
            "title": b["title"],
            "field": b["field"],
            "vote_year": b["vote_year"],
            "vote_month": b["vote_month"],
            "age": b["age"],
        }
        for b in bills
    ]
    trends = analytics.build_trends(docs, metas, vectorizer.vocabulary_)
    (out_dir / "trends.json").write_text(json.dumps(trends, ensure_ascii=False), encoding="utf-8")
    log(f"trends.json written (years={trends['years']}, keywords={len(trends['keywords'])})")

    # ---------------- summary + report -----------------------------------
    clear_caches()  # drop cached JSON so the fresh files are read
    data = get_dashboard_data(age=None)
    model12 = topic_models[str(DEFAULT_K)]
    report_md = build_report_markdown(data, model12, trends)
    report_path = Path(settings.REPORT_PATH)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_md, encoding="utf-8")
    log(f"report written: {report_path} ({len(report_md):,} chars)")

    summary = {
        "snapshot_date": settings.DATA_SNAPSHOT_DATE,
        "kpi": data["kpi"],
        "by_age": data["by_age"],
        "tfidf": {"n_docs": int(X.shape[0]), "n_terms": int(X.shape[1]), "nnz": int(X.nnz)},
        "topic_model": {
            "k": model12["k"],
            "topics": [
                {"id": t["id"], "size": t["size"], "share": t["share"], "label": t["label"]}
                for t in model12["topics"]
            ],
        },
        "similarity_pairs": len(pairs),
        "similarity_min_score": SIM_MIN_SCORE,
        "trend_years": trends["years"],
        "top_fields": data["by_field"][:6],
        "rising": trends["rising"][:5],
        "new_entrants": trends["new_entrants"][:5],
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"summary.json written · elapsed {time.time() - t0:.1f}s")
    print(json.dumps(summary["kpi"], ensure_ascii=False))


if __name__ == "__main__":
    main()
