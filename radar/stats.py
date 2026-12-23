"""Aggregation helpers shared by the dashboard API and the trend report."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Q, Sum

from .fields import FIELD_ORDER
from .models import Bill, Member, PartyVoteStat, normalize_title

AGES = [20, 21, 22]


@lru_cache(maxsize=8)
def load_json(name: str):
    path = Path(settings.ANALYTICS_DIR) / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def clear_caches():
    load_json.cache_clear()


def _pct(a, b) -> float:
    return round(a / b * 100, 2) if b else 0.0


def get_kpi(age: int | None = None) -> dict:
    qs = Bill.objects.all()
    if age in AGES:
        qs = qs.filter(age=age)
    sums = qs.aggregate(
        records=Sum("vote_total"), yes=Sum("vote_yes"), no=Sum("vote_no"),
        abstain=Sum("vote_abstain"), absent=Sum("vote_absent"),
    )
    passed = qs.count()
    voted = qs.filter(vote_total__gt=0).count()
    analyzed = qs.filter(analyzed=True).count()
    yes = int(sums["yes"] or 0)
    no = int(sums["no"] or 0)
    records = int(sums["records"] or 0)
    abstain = int(sums["abstain"] or 0)
    absent = int(sums["absent"] or 0)

    # average per-bill yes rate (찬성/(찬성+반대))
    rates = [b.yes_rate for b in qs.filter(vote_total__gt=0).only("vote_yes", "vote_no")]
    rates = [r for r in rates if r is not None]
    avg_yes_rate = round(sum(rates) / len(rates), 2) if rates else 0.0
    contested = qs.filter(vote_total__gt=0, vote_no__gt=0).count()
    return {
        "passed": passed,
        "voted": voted,
        "analyzed": analyzed,
        "vote_records": records,
        "yes": yes,
        "no": no,
        "abstain": abstain,
        "absent": absent,
        "yes_share": _pct(yes, records),
        "yes_rate": _pct(yes, yes + no),
        "voted_rate": _pct(voted, passed),
        "analyzed_rate": _pct(analyzed, passed),
        "avg_bill_yes_rate": avg_yes_rate,
        "contested_bills": contested,
        "contested_rate": _pct(contested, voted),
        "members": Member.objects.filter(age=age).count() if age in AGES else Member.objects.count(),
    }


def get_by_age() -> list[dict]:
    out = []
    for age in AGES:
        k = get_kpi(age)
        out.append(
            {
                "age": age,
                "passed": k["passed"],
                "voted": k["voted"],
                "analyzed": k["analyzed"],
                "vote_records": k["vote_records"],
                "yes": k["yes"],
                "no": k["no"],
                "abstain": k["abstain"],
                "absent": k["absent"],
                "yes_share": k["yes_share"],
                "yes_rate": k["yes_rate"],
                "voted_rate": k["voted_rate"],
                "avg_bill_yes_rate": k["avg_bill_yes_rate"],
            }
        )
    return out


def get_by_year(age: int | None = None) -> list[dict]:
    qs = Bill.objects.filter(vote_total__gt=0)
    if age in AGES:
        qs = qs.filter(age=age)
    rows = (
        qs.values("vote_year")
        .annotate(
            voted=Count("bill_id"),
            yes=Sum("vote_yes"),
            no=Sum("vote_no"),
            abstain=Sum("vote_abstain"),
            absent=Sum("vote_absent"),
            records=Sum("vote_total"),
        )
        .order_by("vote_year")
    )
    out = []
    for r in rows:
        if not r["vote_year"]:
            continue
        out.append(
            {
                "year": int(r["vote_year"]),
                "voted": r["voted"],
                "yes": int(r["yes"] or 0),
                "no": int(r["no"] or 0),
                "abstain": int(r["abstain"] or 0),
                "absent": int(r["absent"] or 0),
                "records": int(r["records"] or 0),
                "yes_rate": _pct(int(r["yes"] or 0), int(r["yes"] or 0) + int(r["no"] or 0)),
                "yes_share": _pct(int(r["yes"] or 0), int(r["records"] or 0)),
            }
        )
    return out


def get_by_field(age: int | None = None) -> list[dict]:
    qs = Bill.objects.filter(analyzed=True)
    if age in AGES:
        qs = qs.filter(age=age)
    total = qs.count()
    rows = (
        qs.values("field")
        .annotate(
            count=Count("bill_id"),
            voted=Count("bill_id", filter=Q(vote_total__gt=0)),
            yes=Sum("vote_yes"),
            no=Sum("vote_no"),
            records=Sum("vote_total"),
        )
        .order_by("-count")
    )
    # by age breakdown
    age_counts: dict[str, dict[int, int]] = defaultdict(lambda: {20: 0, 21: 0, 22: 0})
    for r in Bill.objects.filter(analyzed=True).values("field", "age").annotate(c=Count("bill_id")):
        age_counts[r["field"]][int(r["age"])] = r["c"]
    out = []
    for r in rows:
        f = r["field"] or "기타·공통"
        out.append(
            {
                "field": f,
                "count": r["count"],
                "share": _pct(r["count"], total),
                "voted": r["voted"],
                "yes_rate": _pct(int(r["yes"] or 0), int(r["yes"] or 0) + int(r["no"] or 0)),
                "by_age": age_counts[f],
                "order": FIELD_ORDER.get(f, 99),
            }
        )
    out.sort(key=lambda x: -x["count"])
    return out


def get_by_party(age: int | None = None) -> list[dict]:
    rows = PartyVoteStat.objects.all()
    if age in AGES:
        rows = rows.filter(age=age)
    agg: dict[str, dict] = {}
    for r in rows:
        a = agg.setdefault(
            r.party,
            {
                "party": r.party,
                "color": r.color,
                "seats": 0,
                "vote_records": 0,
                "yes": 0,
                "no": 0,
                "abstain": 0,
                "absent": 0,
                "by_age": {},
            },
        )
        a["seats"] += r.seats
        a["vote_records"] += r.vote_total
        a["yes"] += r.yes
        a["no"] += r.no
        a["abstain"] += r.abstain
        a["absent"] += r.absent
        a["by_age"][str(r.age)] = {
            "seats": r.seats,
            "yes_rate": r.yes_rate,
            "yes_share": r.yes_share,
            "vote_records": r.vote_total,
        }
    out = list(agg.values())
    for a in out:
        a["yes_share"] = _pct(a["yes"], a["vote_records"])
        a["yes_rate"] = _pct(a["yes"], a["yes"] + a["no"])
        a["absent_rate"] = _pct(a["absent"], a["vote_records"])
    out.sort(key=lambda x: -x["vote_records"])
    return out


def get_top_titles(age: int | None = None, limit: int = 8) -> list[dict]:
    qs = Bill.objects.filter(analyzed=True)
    if age in AGES:
        qs = qs.filter(age=age)
    titles = list(qs.values_list("title", "age"))
    counter: Counter = Counter()
    ages: dict[str, set] = defaultdict(set)
    display: dict[str, str] = {}
    for title, a in titles:
        base = normalize_title(title or "")
        if not base:
            continue
        counter[base] += 1
        ages[base].add(int(a))
        display.setdefault(base, base)
    out = []
    for base, cnt in counter.most_common(limit):
        out.append(
            {
                "base": base,
                "title": f"{base} 일부개정법률안",
                "count": cnt,
                "ages": sorted(ages[base]),
            }
        )
    return out


def _bill_brief(b: Bill) -> dict:
    return {
        "bill_id": b.bill_id,
        "bill_no": b.bill_no,
        "age": b.age,
        "title": b.title,
        "field": b.field,
        "vote_date": b.vote_date.isoformat() if b.vote_date else None,
        "vote_total": b.vote_total,
        "vote_yes": b.vote_yes,
        "vote_no": b.vote_no,
        "vote_abstain": b.vote_abstain,
        "vote_absent": b.vote_absent,
        "yes_rate": b.yes_rate,
        "summary_short": b.summary_short,
    }


def get_top_votes(age: int | None = None, limit: int = 5) -> dict:
    qs = Bill.objects.filter(vote_total__gt=0, analyzed=True)
    if age in AGES:
        qs = qs.filter(age=age)
    contested = [_bill_brief(b) for b in qs.order_by("-vote_no", "-vote_total")[:limit]]
    lowest = [b for b in qs if b.yes_rate is not None]
    lowest.sort(key=lambda b: (b.yes_rate, -b.vote_total))
    lowest = [_bill_brief(b) for b in lowest[:limit]]
    landslide = [_bill_brief(b) for b in qs.order_by("-vote_yes")[:limit]]
    return {"contested": contested, "lowest_yes_rate": lowest, "landslide": landslide}


def get_dashboard_data(age: int | None = None, k: int | None = None) -> dict:
    kpi = get_kpi(age)
    by_age = get_by_age()
    by_year = get_by_year(age)
    by_field = get_by_field(age)
    by_party = get_by_party(age)
    top_titles = get_top_titles(age)
    top_votes = get_top_votes(age)

    trends = load_json("trends.json") or {}
    keywords = trends.get("keywords", [])
    top_keywords = []
    for kw in keywords[:30]:
        if age in AGES:
            cnt = int(kw.get("by_age", {}).get(str(age), 0))
        else:
            cnt = kw.get("docs", 0)
        top_keywords.append(
            {
                "term": kw["term"],
                "docs": cnt,
                "total": kw["total_count"],
                "yearly": kw["yearly"],
                "fields": kw.get("fields", {}),
            }
        )
    top_keywords.sort(key=lambda x: -x["docs"])

    all_kpi = get_kpi(None)
    model = None
    models = load_json("topic_models.json") or {}
    if models:
        chosen = models.get(str(k)) if k is not None else models.get("12")
        if chosen is None:
            chosen = next(iter(models.values()))
        model = {"k": chosen.get("k"), "n_terms": chosen.get("n_terms"), "n_tokens": chosen.get("n_tokens")}

    return {
        "snapshot_date": settings.DATA_SNAPSHOT_DATE,
        "age": age,
        "kpi": kpi,
        "all_kpi": all_kpi,
        "by_age": by_age,
        "by_year": by_year,
        "by_field": by_field,
        "by_party": by_party,
        "top_titles": top_titles,
        "top_votes": top_votes,
        "top_keywords": top_keywords,
        "topic_model": model,
    }
