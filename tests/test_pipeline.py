"""Pipeline unit tests + full-database integrity checks.

Unit tests run anywhere (CI included).  Integrity tests inspect the built
SQLite database and are skipped when `data/policyradar.sqlite3` is absent
(run `scripts/ingest_laws_radar.py` + `scripts/build_analytics.py` first).
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from radar import analytics  # noqa: E402
from radar.fields import FIELD_NAMES, classify_field  # noqa: E402
from radar.md import md_to_html  # noqa: E402
from radar.nlp import build_document, fallback_nouns, normalize, tokenize  # noqa: E402


# ---------------------------------------------------------------------------
# Tokenizer / field classifier
# ---------------------------------------------------------------------------
def test_normalize_strips_particles_and_summary_endings():
    assert normalize("주택법을") == "주택법"
    assert normalize("신설함") == "신설"
    assert normalize("해소하기") == "해소"
    assert normalize("자동차관리법") == "자동차관리법"


def test_fallback_nouns_filters_stopwords_and_short_tokens():
    tokens = fallback_nouns("주택 임대차 보호를 강화하고 지원 규정을 마련함")
    assert "주택" in tokens
    assert "지원" not in tokens  # generic legislative word
    assert "규정" not in tokens
    assert "마련" not in tokens
    assert all(len(t) >= 2 for t in tokens)


def test_build_document_includes_title_and_keywords_but_not_summary():
    doc = build_document("주택법 일부개정법률안", "주택, 임대", "임차인 보호", "신설함 개선함")
    assert "주택법" in doc
    assert "임대" in doc
    assert "임차인" in doc
    assert "신설함" not in doc
    assert doc.count("주택") >= 2


def test_tokenize_okt_flag_falls_back_gracefully():
    # KoNLPy is optional; the flag must never crash when it is absent.
    tokens = tokenize("학교보건법 학생 건강관리", use_okt=True)
    assert isinstance(tokens, list)
    assert len(tokens) > 0


def test_field_classification_rules():
    assert classify_field("도시 및 주거환경정비법 일부개정법률안", "", "") == "국토·건설·주택"
    assert classify_field("국민건강보험법 일부개정법률안", "", "") == "복지·보건·의료"
    assert classify_field("공직선거법 일부개정법률안", "", "") == "정치·선거·국회·행정"
    assert classify_field("자동차관리법 일부개정법률안", "", "") == "교통·물류·항공"
    assert classify_field("알수없는법률안", "아무키워드", "아무내용") == "기타·공통"
    assert len(FIELD_NAMES) == 17  # 16 fields + 기타·공통
    assert FIELD_NAMES[-1] == "기타·공통"


# ---------------------------------------------------------------------------
# TF-IDF / K-Means / MDS / similarity / trends on a synthetic corpus
# ---------------------------------------------------------------------------
SYNTH_DOCS = [
    # housing cluster
    "주택법 주택 임대차 임차인 보증금 전세 계약 갱신",
    "민간임대주택법 임대사업자 임차인 주택 임대 등록",
    "공공주택특별법 공공주택 입주자 임대 주거 지원",
    "주택임대차보호법 임차인 보증금 주택 계약 갱신",
    "전세사기피해자법 전세 사기 임차인 보증금 피해",
    # education cluster
    "초중등교육법 학교 학생 교원 교육 과정 수업",
    "학교보건법 학생 건강 학교 보건 교육 교원",
    "교육기본법 학교 교육 학생 학습권 교원",
    "장애인교육법 특수교육 학생 학교 교원 지원",
    "유아교육법 유치원 유아 교육 교원 과정",
]
SYNTH_METAS = [
    {"bill_id": f"B{i:02d}", "title": f"법률{i}", "field": "국토·건설·주택" if i < 5 else "교육",
     "vote_year": 2023 if i % 2 == 0 else 2024, "vote_month": "2023-05" if i % 2 == 0 else "2024-08", "age": 22 if i > 4 else 21}
    for i in range(len(SYNTH_DOCS))
]


@pytest.fixture(scope="module")
def synth_model():
    vec, X = analytics.fit_tfidf(SYNTH_DOCS, min_df=2, max_df=0.9)
    analytics.set_vocabulary(vec)
    res = analytics.topic_model_from_matrix(
        X, SYNTH_DOCS, k=2, bill_ids=[m["bill_id"] for m in SYNTH_METAS],
        titles=[m["title"] for m in SYNTH_METAS],
    )
    return vec, X, res


def test_tfidf_and_topic_model_structure(synth_model):
    vec, X, res = synth_model
    model = res["model"]
    assert X.shape[0] == len(SYNTH_DOCS)
    assert model["k"] == 2
    assert len(model["topics"]) == 2
    shares = [t["share"] for t in model["topics"]]
    assert math.isclose(sum(shares), 1.0, rel_tol=1e-2)
    for t in model["topics"]:
        assert -1.05 <= t["x"] <= 1.05 and -1.05 <= t["y"] <= 1.05
        assert t["candidates"], "each topic should expose candidate terms"
        cand = t["candidates"][0]
        assert {"term", "overall", "topic_count", "p_w", "p_w_t"} <= cand.keys()
        assert len(t["bill_ids"]) == t["size"]
        assert t["centroid_terms"]
    labels = res["labels"]
    assert set(labels) == {0, 1}


def test_clusters_separate_housing_and_education(synth_model):
    _, _, res = synth_model
    labels = res["labels"]
    # bills 0-4 are housing, 5-9 education
    assert len(set(labels[:5])) == 1
    assert len(set(labels[5:])) == 1
    assert labels[0] != labels[5]


def test_relevance_formula_and_top_terms(synth_model):
    _, _, res = synth_model
    cands = res["model"]["topics"][0]["candidates"]
    hi = analytics.relevance(0.9, p_w_t=0.2, p_w=0.1)   # frequent within topic
    lo = analytics.relevance(0.9, p_w_t=0.01, p_w=0.1)  # rare within topic
    assert hi > lo
    top = analytics.top_relevant_terms(cands, lam=0.6, top_n=5)
    assert len(top) <= 5
    assert top[0]["term"]


def test_hierarchical_clustering_returns_labels(synth_model):
    _, X, _ = synth_model
    labels = analytics.hierarchical_clusters(X, k=2)
    assert len(labels) == len(SYNTH_DOCS)
    assert len(set(labels)) == 2


def test_top_similar_pairs():
    vec, X = analytics.fit_tfidf(SYNTH_DOCS, min_df=2, max_df=0.9)
    pairs = analytics.top_similar_pairs(X, [f"B{i:02d}" for i in range(len(SYNTH_DOCS))], top_n=3, min_score=0.05)
    assert pairs
    for a, b, score in pairs:
        assert a != b
        assert 0.05 <= score <= 1.0001
    by_bill: dict[str, list[str]] = {}
    for a, b, _ in pairs:
        by_bill.setdefault(a, []).append(b)
    # housing bills are more similar to other housing bills
    assert any(b in {f"B{i:02d}" for i in range(5)} for b in by_bill["B00"])


def test_build_trends(synth_model):
    vec, _, _ = synth_model
    trends = analytics.build_trends(SYNTH_DOCS, SYNTH_METAS, vec.vocabulary_)
    assert trends["years"] == [2023, 2024]
    assert trends["n_bills"] == len(SYNTH_DOCS)
    assert trends["n_dated"] == len(SYNTH_DOCS)
    assert "keywords" in trends and trends["keywords"][0]["docs"] > 0
    for kw in trends["keywords"][:5]:
        assert len(kw["yearly"]) == 2
        assert len(kw["monthly"]) == len(trends["months"])
        assert set(kw["by_age"].keys()) <= {"21", "22"}
    assert "field_trend" in trends and trends["field_trend"]
    ft = trends["field_trend"][0]
    assert "shares" in ft and len(ft["shares"]) == 2
    assert isinstance(trends["rising"], list)
    assert isinstance(trends["new_entrants"], list)


def test_md_to_html_renders_headings_tables_lists():
    html = md_to_html("# 제목\n\n- 항목 **굵게**\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n")
    assert "<h1>제목</h1>" in html
    assert "<strong>굵게</strong>" in html
    assert "<table" in html and "<th>A</th>" in html
    assert "<li>" in html


# ---------------------------------------------------------------------------
# Full database integrity (skipped when the SQLite DB isn't built)
# ---------------------------------------------------------------------------
DB_PATH = Path(os.environ.get("POLICYRADAR_DB", ROOT / "data" / "policyradar.sqlite3"))
needs_db = pytest.mark.skipif(not DB_PATH.exists(), reason="policyradar.sqlite3 not built (run scripts/ingest_laws_radar.py)")


@pytest.fixture(scope="module")
def django_db_setup_light():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "policyradar.settings")
    import django

    django.setup()


@needs_db
def test_full_db_counts(django_db_setup_light):
    from django.db.models import Sum

    from radar.models import Bill, BillPartyVote, BillSimilarity, Member, PartyVoteStat

    assert Bill.objects.count() == 8023
    assert Bill.objects.filter(analyzed=True).count() == 6542
    assert Bill.objects.filter(vote_total__gt=0).count() == 7237
    sums = Bill.objects.aggregate(records=Sum("vote_total"), yes=Sum("vote_yes"), no=Sum("vote_no"))
    assert sums["records"] == 2155210
    assert sums["yes"] == 1491211
    assert sums["no"] == 15576
    assert Member.objects.count() == 942
    assert PartyVoteStat.objects.count() == 37
    assert BillPartyVote.objects.count() > 50000
    assert BillSimilarity.objects.count() > 50000

    for age, passed in [(20, 3767), (21, 3550), (22, 706)]:
        assert Bill.objects.filter(age=age).count() == passed


@needs_db
def test_full_db_analysis_fields(django_db_setup_light):
    from radar.models import Bill, BillSimilarity

    assert Bill.objects.filter(analyzed=True, tfidf_topic__isnull=True).count() == 0
    assert Bill.objects.filter(analyzed=True, field="").count() == 0
    assert BillSimilarity.objects.filter(score__gte=0.12).count() == BillSimilarity.objects.count()
    top = BillSimilarity.objects.order_by("-score").first()
    assert 0.12 <= top.score <= 1.0
    # vote_date parsed for analysed bills with roll-call records
    dated = Bill.objects.filter(analyzed=True, vote_total__gt=0, vote_date__isnull=False).count()
    assert dated > 6300


@needs_db
def test_analytics_artifacts_are_consistent(django_db_setup_light):
    base = ROOT / "data" / "analytics"
    models = json.loads((base / "topic_models.json").read_text(encoding="utf-8"))
    assert set(models.keys()) == {"8", "12", "16"}
    for k, model in models.items():
        assert model["k"] == int(k)
        assert abs(sum(t["share"] for t in model["topics"]) - 1.0) < 0.01
        assert sum(t["size"] for t in model["topics"]) == model["n_docs"] == 6542
        for t in model["topics"]:
            assert t["candidates"]
            assert len(t["bill_ids"]) == t["size"]

    trends = json.loads((base / "trends.json").read_text(encoding="utf-8"))
    assert trends["n_bills"] == 6542
    assert len(trends["years"]) == 10  # 2016 ~ 2025
    assert len(trends["keywords"]) == 140
    assert trends["keywords"][0]["docs"] >= trends["keywords"][-1]["docs"]

    report = (ROOT / "reports" / "policy_trend_report.md").read_text(encoding="utf-8")
    assert "정책 키워드 변화 분석 보고서" in report
    assert "8,023" in report and "2,155,210" in report
    assert "데이터 한계" in report
