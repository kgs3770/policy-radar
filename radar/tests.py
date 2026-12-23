"""Django tests for PolicyRadar views, API and models.

Uses a tiny synthetic dataset + temporary analytics JSON (override_settings)
so the suite runs anywhere, including CI, without the 90MB SQLite database.
The full-data integrity checks live in `tests/test_pipeline.py`.
"""
from __future__ import annotations

import json
import tempfile
from datetime import date
from pathlib import Path

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import (
    Bill,
    BillPartyVote,
    BillSimilarity,
    Member,
    Party,
    PartyVoteStat,
    normalize_title,
)
from .stats import clear_caches

TMP_DIR = Path(tempfile.mkdtemp(prefix="policyradar-test-"))

TOPIC_MODELS = {
    "8": {
        "k": 8, "method": "kmeans", "n_docs": 3, "n_terms": 10, "n_tokens": 120,
        "topics": [
            {
                "id": 1, "size": 2, "share": 0.6667, "x": 0.1, "y": -0.2,
                "label": "주택 · 임대 · 임차인", "centroid_terms": ["주택", "임대", "임차인"],
                "candidates": [
                    {"term": "주택", "overall": 3, "topic_count": 2, "p_w": 0.3, "p_w_t": 0.2},
                    {"term": "임대", "overall": 1, "topic_count": 1, "p_w": 0.1, "p_w_t": 0.1},
                ],
                "top_bills": [{"bill_id": "B1", "title": "주택법 일부개정법률안"}],
                "bill_ids": ["B1", "B2"],
            },
            {
                "id": 2, "size": 1, "share": 0.3333, "x": -0.4, "y": 0.5,
                "label": "학교 · 교육", "centroid_terms": ["학교", "교육"], "candidates": [],
                "top_bills": [], "bill_ids": ["B3"],
            },
        ],
    },
    "12": {
        "k": 12, "method": "kmeans", "n_docs": 3, "n_terms": 10, "n_tokens": 120,
        "topics": [
            {
                "id": 1, "size": 2, "share": 0.6667, "x": 0.1, "y": -0.2,
                "label": "주택 · 임대 · 임차인", "centroid_terms": ["주택", "임대", "임차인"],
                "candidates": [
                    {"term": "주택", "overall": 3, "topic_count": 2, "p_w": 0.3, "p_w_t": 0.2},
                    {"term": "임대", "overall": 1, "topic_count": 1, "p_w": 0.1, "p_w_t": 0.1},
                ],
                "top_bills": [{"bill_id": "B1", "title": "주택법 일부개정법률안"}],
                "bill_ids": ["B1", "B2"],
            },
        ],
    },
}
TRENDS = {
    "years": [2023, 2024], "months": ["2024-08"], "n_bills": 3, "n_dated": 3, "n_undated": 0,
    "keywords": [
        {"term": "주택", "docs": 2, "total_count": 5, "yearly": [1, 1], "monthly": [1],
         "by_age": {"21": 1, "22": 1}, "fields": {"국토·건설·주택": 2}},
        {"term": "임대", "docs": 1, "total_count": 2, "yearly": [0, 1], "monthly": [1],
         "by_age": {"22": 1}, "fields": {"국토·건설·주택": 1}},
    ],
    "rising": [{"term": "임대", "c2023": 0, "c2024": 1, "rate2023": 0.0, "rate2024": 10.0,
                "growth": 1.0, "total": 1, "fields": {}}],
    "new_entrants": [{"term": "임대", "first_year": 2024, "total": 1, "yearly": [0, 1], "fields": {}}],
    "field_trend": [{"field": "국토·건설·주택", "yearly": [1, 2], "shares": [50.0, 66.7],
                     "total": 3, "growth": 0.33, "slope": 1.0}],
}
REPORT_MD = "# PolicyRadar 테스트 보고서\n\n## 1. 개요\n\n- 가결 법률안 3건\n\n| 항목 | 값 |\n| --- | --- |\n| 주택 | 2 |\n"


def _write_analytics(dir_path: Path):
    dir_path.mkdir(parents=True, exist_ok=True)
    (dir_path / "topic_models.json").write_text(json.dumps(TOPIC_MODELS, ensure_ascii=False), encoding="utf-8")
    (dir_path / "trends.json").write_text(json.dumps(TRENDS, ensure_ascii=False), encoding="utf-8")


_write_analytics(TMP_DIR / "analytics")
(TMP_DIR / "report.md").write_text(REPORT_MD, encoding="utf-8")


@override_settings(ANALYTICS_DIR=TMP_DIR / "analytics", REPORT_PATH=TMP_DIR / "report.md")
class PolicyRadarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Party.objects.create(name="테스트당", color="#123456")
        PartyVoteStat.objects.create(
            age=22, party="테스트당", color="#123456", seats=2, vote_total=100,
            yes=80, no=5, abstain=5, absent=10,
        )
        PartyVoteStat.objects.create(
            age=21, party="테스트당", color="#123456", seats=1, vote_total=50,
            yes=40, no=5, abstain=0, absent=5,
        )
        Member.objects.create(
            age=22, member_id="M1", name="홍길동", party="테스트당", district="서울",
            gender="남", vote_total=100, vote_yes=80, vote_no=5, vote_abstain=5, vote_absent=10,
        )

        cls.b1 = Bill.objects.create(
            bill_id="B1", bill_no=2200001, age=22, title="주택법 일부개정법률안", passed=True,
            analyzed=True, field="국토·건설·주택", topic_gemini=1, topic_label="주택, 임대, 임차인",
            key_text="주택 임대 임차인 전세", summary_short="주택 임대차 보호를 강화함",
            summary_long="주택 임대차 보호 제도를 개선하는 내용", full_text="제안이유 원문입니다.",
            url="https://likms.assembly.go.kr/bill/billDetail.do?billId=B1",
            vote_date=date(2024, 8, 28), vote_year=2024, vote_month="2024-08",
            vote_total=160, vote_yes=150, vote_no=2, vote_abstain=3, vote_absent=5,
            tfidf_topic=0,
        )
        cls.b2 = Bill.objects.create(
            bill_id="B2", bill_no=2200002, age=22, title="주택법 일부개정법률안(대안)", passed=True,
            analyzed=True, field="국토·건설·주택", topic_label="주택, 임대", key_text="주택 임대",
            summary_short="임대차 신고제를 정비함", summary_long="임대차 신고제 정비",
            vote_date=date(2024, 8, 28), vote_year=2024, vote_month="2024-08",
            vote_total=150, vote_yes=148, vote_no=0, vote_abstain=1, vote_absent=1,
            tfidf_topic=0,
        )
        cls.b3 = Bill.objects.create(
            bill_id="B3", bill_no=2100003, age=21, title="학교보건법 일부개정법률안", passed=True,
            analyzed=True, field="교육", topic_label="학교, 교육", key_text="학교 교육 학생",
            summary_short="학교 보건을 강화함", summary_long="학교 보건 강화",
            vote_date=date(2023, 5, 1), vote_year=2023, vote_month="2023-05",
            vote_total=100, vote_yes=90, vote_no=5, vote_abstain=0, vote_absent=5,
            tfidf_topic=1,
        )
        # passed bill without text analysis
        cls.b4 = Bill.objects.create(
            bill_id="B4", bill_no=2200004, age=22, title="", passed=True, analyzed=False,
            vote_total=0,
        )
        BillPartyVote.objects.create(bill=cls.b1, party="테스트당", color="#123456", yes=80, no=2, abstain=3, absent=5)
        BillPartyVote.objects.create(bill=cls.b1, party="다른당", color="#654321", yes=20, no=10, abstain=0, absent=10)
        BillSimilarity.objects.create(bill=cls.b1, similar=cls.b2, score=0.55)
        BillSimilarity.objects.create(bill=cls.b1, similar=cls.b3, score=0.20)
        cls.client = Client()

    def setUp(self):
        clear_caches()

    # ------------------------------------------------------------ pages
    def test_pages_return_200(self):
        for url in ["/", "/network/", "/topics/", "/trends/", "/report/", "/bills/"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_bill_detail_page_and_404(self):
        self.assertEqual(self.client.get(f"/bills/{self.b1.bill_id}/").status_code, 200)
        self.assertEqual(self.client.get("/bills/DOES-NOT-EXIST/").status_code, 404)

    def test_report_download_is_markdown(self):
        res = self.client.get("/report/download/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/markdown", res["Content-Type"])
        self.assertIn("# PolicyRadar 테스트 보고서", res.content.decode("utf-8"))

    # ------------------------------------------------------------ dashboard API
    def test_dashboard_api_schema_and_values(self):
        res = self.client.get("/api/dashboard/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        for key in ["kpi", "by_age", "by_year", "by_field", "by_party", "top_titles", "top_votes", "top_keywords"]:
            self.assertIn(key, data)
        kpi = data["kpi"]
        self.assertEqual(kpi["passed"], 4)
        self.assertEqual(kpi["voted"], 3)
        self.assertEqual(kpi["analyzed"], 3)
        self.assertEqual(kpi["vote_records"], 410)
        self.assertEqual(kpi["yes"], 388)
        self.assertEqual(kpi["no"], 7)
        self.assertAlmostEqual(kpi["yes_rate"], 388 / 395 * 100, places=1)
        self.assertEqual(len(data["by_age"]), 3)
        self.assertEqual(len(data["by_field"]), 2)
        self.assertEqual(data["top_keywords"][0]["term"], "주택")

    def test_dashboard_api_age_filter(self):
        data = self.client.get("/api/dashboard/?age=22").json()
        self.assertEqual(data["age"], 22)
        self.assertEqual(data["kpi"]["passed"], 3)
        self.assertEqual(data["kpi"]["voted"], 2)
        self.assertTrue(all(y["year"] == 2024 for y in data["by_year"]))
        # age list always contains all ages for the comparison chart
        self.assertEqual({a["age"] for a in data["by_age"]}, {20, 21, 22})

    # ------------------------------------------------------------ bills API
    def test_bills_api_search_filter_and_pagination(self):
        data = self.client.get("/api/bills/?q=주택").json()
        self.assertEqual(data["count"], 2)
        self.assertEqual({r["bill_id"] for r in data["results"]}, {"B1", "B2"})
        # default scope = analyzed only
        self.assertEqual(self.client.get("/api/bills/").json()["count"], 3)
        # explicitly include unanalysed
        self.assertEqual(self.client.get("/api/bills/?analyzed=0").json()["count"], 4)
        # field & age filter
        data = self.client.get("/api/bills/?field=교육&age=21").json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["bill_id"], "B3")
        # pagination
        page = self.client.get("/api/bills/?per_page=1&page=2").json()
        self.assertEqual(page["per_page"], 1)
        self.assertEqual(page["page"], 2)
        self.assertEqual(len(page["results"]), 1)

    def test_bills_export_csv_and_json(self):
        csv_res = self.client.get("/api/bills/export/?format=csv&q=주택")
        self.assertEqual(csv_res.status_code, 200)
        body = csv_res.content.decode("utf-8-sig")
        self.assertIn("bill_id", body.splitlines()[0])
        self.assertIn("B1", body)
        json_res = self.client.get("/api/bills/export/?format=json&q=주택")
        self.assertEqual(json_res.status_code, 200)
        self.assertEqual(json_res.json()["count"], 2)

    def test_bill_detail_api_relations(self):
        res = self.client.get(f"/api/bills/{self.b1.bill_id}/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["bill_id"], "B1")
        self.assertIn("similar", data)
        self.assertEqual(data["similar"][0]["bill_id"], "B2")
        self.assertAlmostEqual(data["similar"][0]["score"], 0.55, places=2)
        self.assertTrue(any(p["party"] == "테스트당" for p in data["party_votes"]))
        self.assertEqual(len(data["party_votes"]), 2)
        self.assertEqual(len(data["years"]), 2)
        self.assertEqual([k["year"] for k in data["years"]], [2023, 2024])
        self.assertEqual(data["keywords"], ["주택", "임대", "임차인"])
        self.assertEqual(data["topic_info"]["id"], 1)

    # ------------------------------------------------------------ network API
    def test_network_api_nodes_and_links(self):
        res = self.client.get("/api/network/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["nodes"])
        self.assertTrue(data["links"])
        ids = {n["i"] for n in data["nodes"]}
        for l in data["links"]:
            self.assertIn(l["source"], ids)
            self.assertIn(l["target"], ids)
            self.assertGreaterEqual(l["score"], 0.12)
        # field filter
        data2 = self.client.get("/api/network/?field=교육").json()
        self.assertEqual({n["id"] for n in data2["nodes"]}, {"B3"})
        # search expands with neighbours
        data3 = self.client.get("/api/network/?q=주택").json()
        self.assertGreaterEqual(len(data3["nodes"]), 2)

    # ------------------------------------------------------------ topics API
    def test_topics_api_and_topic_bills(self):
        res = self.client.get("/api/topics/?k=12")
        self.assertEqual(res.status_code, 200)
        model = res.json()
        self.assertEqual(model["k"], 12)
        self.assertEqual(len(model["topics"]), 1)
        self.assertNotIn("bill_ids", model["topics"][0])  # removed from map payload
        self.assertEqual(self.client.get("/api/topics/?k=99").status_code, 404)

        bills = self.client.get("/api/topics/12/1/bills/").json()
        self.assertEqual(bills["count"], 2)
        self.assertEqual({r["bill_id"] for r in bills["results"]}, {"B1", "B2"})
        self.assertEqual(self.client.get("/api/topics/12/9/bills/").status_code, 404)

    # ------------------------------------------------------------ trends API
    def test_trends_api_and_keyword_bills(self):
        res = self.client.get("/api/trends/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["years"], [2023, 2024])
        kw = self.client.get("/api/trends/keyword/?kw=주택").json()
        self.assertEqual(kw["keyword"], "주택")
        self.assertEqual(kw["count"], 2)
        self.assertEqual(kw["stats"]["docs"], 2)
        self.assertEqual(self.client.get("/api/trends/keyword/").status_code, 400)

    # ------------------------------------------------------------ model helpers
    def test_bill_properties_and_normalize_title(self):
        self.assertEqual(normalize_title("주택법 일부개정법률안(대안)"), "주택법")
        self.assertEqual(self.b1.yes_rate, round(150 / 152 * 100, 1))
        self.assertEqual(self.b1.yes_share, round(150 / 160 * 100, 1))
        self.assertIsNone(self.b4.yes_rate)

    def test_party_vote_stat_rates(self):
        p = PartyVoteStat.objects.get(age=22, party="테스트당")
        self.assertEqual(p.yes_share, 80.0)
        self.assertEqual(p.yes_rate, round(80 / 85 * 100, 1))
        self.assertEqual(Member.objects.get(age=22).yes_rate, round(80 / 85 * 100, 1))

    def test_reverse_urls(self):
        self.assertEqual(reverse("dashboard"), "/")
        self.assertEqual(reverse("network"), "/network/")
        self.assertEqual(reverse("topics"), "/topics/")
        self.assertEqual(reverse("trends"), "/trends/")
        self.assertEqual(reverse("bills"), "/bills/")
