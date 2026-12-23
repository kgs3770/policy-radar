"""Markdown report generation for the policy keyword trend analysis."""
from __future__ import annotations

from datetime import datetime


def _num(n) -> str:
    return f"{int(n):,}"


def _table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def build_report_markdown(data: dict, topic_model: dict, trends: dict) -> str:
    kpi = data["kpi"]
    years = trends.get("years", [])
    lines: list[str] = []
    lines.append("# PolicyRadar 정책 키워드 변화 분석 보고서")
    lines.append("")
    lines.append(
        f"> 자동 생성: `scripts/build_analytics.py` · 데이터 기준일 {data.get('snapshot_date', '')} · "
        f"원본 데이터: `kgs3770/laws-radar` (국회 의안정보 OpenAPI 수집분)"
    )
    lines.append("")
    lines.append("## 1. 분석 개요")
    lines.append("")
    lines.append(
        f"- 분석 대상: 제20·21·22대 국회 **가결(원안·수정가결) 법률안 {_num(kpi['passed'])}건** 중 "
        f"키워드·요약 텍스트가 확보된 **{_num(kpi['analyzed'])}건**"
    )
    lines.append(
        f"- 본회의 표결 기록: **{_num(kpi['vote_records'])}건** (표결 법안 {_num(kpi['voted'])}건, "
        f"찬성 {_num(kpi['yes'])} · 반대 {_num(kpi['no'])} · 기권 {_num(kpi['abstain'])} · 불참 {_num(kpi['absent'])})"
    )
    lines.append(
        f"- 전체 표결 기록 중 찬성 비중 **{kpi['yes_share']}%**, 찬반 기준 찬성률 **{kpi['yes_rate']}%**, "
        f"법안별 평균 찬성률 **{kpi['avg_bill_yes_rate']}%**"
    )
    lines.append(
        f"- 텍스트 분석: 정규표현식 기반 한국어 토큰화 → TF-IDF(max_features 4,000) → "
        f"K-Means(k={topic_model.get('k')}) → Jensen-Shannon MDS 2D 토픽 거리맵"
    )
    lines.append("")
    lines.append("### 데이터 한계 (반드시 함께 읽기)")
    lines.append("")
    lines.append("- 원본은 **가결 법률안만** 수록하므로 '전체 발의 대비 가결률'은 제공하지 않는다.")
    lines.append("- 법안 소관위원회 컬럼이 없어 **키워드 사전 기반 16개 정책 분야(자체 분류)** 로 대체했다.")
    lines.append("- 키워드·요약 텍스트가 없는 1,481건은 분야·키워드 분석에서 제외했다.")
    lines.append("- 22대 데이터는 최종 표결일 2025-05-01까지 수록분이다.")
    lines.append("")
    lines.append("## 2. 대수별 현황")
    lines.append("")
    lines.append(
        _table(
            ["대수", "가결 법률안", "표결 법안", "표결 기록", "찬성", "반대", "찬성 비중", "찬반 찬성률", "분석 법안"],
            [
                [
                    f"제{a['age']}대",
                    _num(a["passed"]),
                    _num(a["voted"]),
                    _num(a["vote_records"]),
                    _num(a["yes"]),
                    _num(a["no"]),
                    f"{a['yes_share']}%",
                    f"{a['yes_rate']}%",
                    _num(a["analyzed"]),
                ]
                for a in data["by_age"]
            ],
        )
    )
    lines.append("")
    lines.append("## 3. 연도별 처리 추이 (표결일 기준)")
    lines.append("")
    lines.append(
        _table(
            ["연도", "표결 법안", "찬성", "반대", "기권", "불참", "찬성 비중", "찬반 찬성률"],
            [
                [
                    y["year"],
                    _num(y["voted"]),
                    _num(y["yes"]),
                    _num(y["no"]),
                    _num(y["abstain"]),
                    _num(y["absent"]),
                    f"{y['yes_share']}%",
                    f"{y['yes_rate']}%",
                ]
                for y in data["by_year"]
            ],
        )
    )
    lines.append("")
    lines.append("## 4. 정책 분야별 현황 (키워드 사전 자체 분류)")
    lines.append("")
    lines.append(
        _table(
            ["순위", "정책 분야", "분석 법안", "비중", "표결 법안", "찬반 찬성률"],
            [
                [i + 1, f["field"], _num(f["count"]), f"{f['share']}%", _num(f["voted"]), f"{f['yes_rate']}%"]
                for i, f in enumerate(data["by_field"][:16])
            ],
        )
    )
    lines.append("")
    lines.append("## 5. 키워드 TOP 20 (전체 기간 문서빈도)")
    lines.append("")
    kw_rows = []
    for i, kw in enumerate(data["top_keywords"][:20]):
        top_fields = ", ".join(list(kw.get("fields", {}).keys())[:2])
        kw_rows.append([i + 1, kw["term"], _num(kw["docs"]), top_fields])
    lines.append(_table(["순위", "키워드", "언급 법안 수", "주요 분야"], kw_rows))
    lines.append("")
    lines.append("## 6. 급상승 키워드 (2023 → 2024 문서빈도)")
    lines.append("")
    lines.append(
        _table(
            ["키워드", "2023", "2024", "증가율", "전체 언급"],
            [
                [r["term"], r["c2023"], r["c2024"], f"{r['growth']:+.2f}", _num(r["total"])]
                for r in trends.get("rising", [])
            ],
        )
    )
    lines.append("")
    lines.append("## 7. 신규 등장 키워드 (2022년 이후 첫 등장)")
    lines.append("")
    lines.append(
        _table(
            ["키워드", "첫 등장 연도", "전체 언급", "연도별 추이"],
            [
                [r["term"], r["first_year"], _num(r["total"]), " · ".join(str(x) for x in r["yearly"])]
                for r in trends.get("new_entrants", [])
            ],
        )
    )
    lines.append("")
    lines.append("## 8. 지속 증가 분야")
    lines.append("")
    lines.append(
        _table(
            ["정책 분야", "전체 법안", "전년 대비 비중증가", "비중 기울기", "연도별 추이"],
            [
                [r["field"], _num(r["total"]), f"{r['growth']:+.2f}", f"{r['slope']:+.2f}", " · ".join(str(x) for x in r["shares"]) + " (%)"]
                for r in trends.get("field_trend", [])[:10]
            ],
        )
    )
    lines.append("")
    lines.append("## 9. 정당별 표결 성향 (표결 기록 기준)")
    lines.append("")
    lines.append(
        _table(
            ["정당", "의석 합(연인원)", "표결 기록", "찬성 비중", "찬반 찬성률", "불참 비중"],
            [
                [p["party"], _num(p["seats"]), _num(p["vote_records"]), f"{p['yes_share']}%", f"{p['yes_rate']}%", f"{p['absent_rate']}%"]
                for p in data["by_party"][:12]
            ],
        )
    )
    lines.append("")
    lines.append("## 10. 토픽 모델링 결과 (TF-IDF + K-Means, k=%s)" % topic_model.get("k"))
    lines.append("")
    lines.append(
        _table(
            ["토픽", "법안 수", "비중", "대표 용어", "대표 법안"],
            [
                [
                    t["id"],
                    _num(t["size"]),
                    f"{round(t['share'] * 100, 1)}%",
                    ", ".join(t["centroid_terms"][:6]),
                    t["top_bills"][0]["title"] if t.get("top_bills") else "",
                ]
                for t in topic_model.get("topics", [])
            ],
        )
    )
    lines.append("")
    lines.append("## 11. 정당별 표결에서 반대가 많았던 법안 TOP 5")
    lines.append("")
    lines.append(
        _table(
            ["법안", "대수", "표결일", "찬성", "반대", "찬성률"],
            [
                [
                    b["title"],
                    b["age"],
                    b["vote_date"] or "",
                    _num(b["vote_yes"]),
                    _num(b["vote_no"]),
                    f"{b['yes_rate']}%",
                ]
                for b in data["top_votes"]["contested"]
            ],
        )
    )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"_보고서 생성 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_")
    lines.append("")
    return "\n".join(lines)
