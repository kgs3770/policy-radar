"""JSON / CSV API endpoints for PolicyRadar."""
from __future__ import annotations

import csv
import io
import math

from django.db.models import Count, F, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404

from .models import Bill, BillPartyVote, BillSimilarity, PartyVoteStat
from .stats import get_dashboard_data, load_json

AGES = [20, 21, 22]


def _age_param(request):
    raw = request.GET.get("age", "")
    if raw in ("20", "21", "22"):
        return int(raw)
    return None


def _brief(b: Bill) -> dict:
    return {
        "bill_id": b.bill_id,
        "bill_no": b.bill_no,
        "age": b.age,
        "title": b.title,
        "field": b.field,
        "topic": b.tfidf_topic,
        "vote_date": b.vote_date.isoformat() if b.vote_date else None,
        "vote_total": b.vote_total,
        "vote_yes": b.vote_yes,
        "vote_no": b.vote_no,
        "vote_abstain": b.vote_abstain,
        "vote_absent": b.vote_absent,
        "yes_rate": b.yes_rate,
        "summary_short": b.summary_short,
        "topic_label": b.topic_label,
    }


def _filter_bills(request):
    qs = Bill.objects.all()
    q = (request.GET.get("q") or "").strip()
    if q:
        cond = (
            Q(title__icontains=q)
            | Q(key_text__icontains=q)
            | Q(topic_label__icontains=q)
            | Q(summary_short__icontains=q)
            | Q(field__icontains=q)
        )
        if q.isdigit():
            cond |= Q(bill_no=int(q)) | Q(bill_id__icontains=q)
        qs = qs.filter(cond)
    field = (request.GET.get("field") or "").strip()
    if field and field != "all":
        qs = qs.filter(field=field)
    age = _age_param(request)
    if age:
        qs = qs.filter(age=age)
    year = request.GET.get("year", "")
    if year.isdigit():
        qs = qs.filter(vote_year=int(year))
    topic = request.GET.get("topic", "")
    if topic.isdigit():
        qs = qs.filter(tfidf_topic=int(topic))
    analyzed = request.GET.get("analyzed", "1")
    if analyzed == "1":
        qs = qs.filter(analyzed=True)

    sort = request.GET.get("sort", "date")
    if sort == "yes_rate":
        qs = qs.annotate(
            _rate=F("vote_yes") * 1.0 / (F("vote_yes") + F("vote_no") + 0.0001)
        ).order_by("-_rate", "-vote_total")
    elif sort == "no":
        qs = qs.order_by("-vote_no", "-vote_total")
    elif sort == "yes":
        qs = qs.order_by("-vote_yes")
    elif sort == "title":
        qs = qs.order_by("title")
    else:
        qs = qs.order_by("-vote_date", "-vote_total")
    return qs


def dashboard_api(request):
    age = _age_param(request)
    k = request.GET.get("k", "")
    data = get_dashboard_data(age=age, k=int(k) if k.isdigit() else None)
    return JsonResponse(data)


def bills_api(request):
    qs = _filter_bills(request)
    total = qs.count()
    try:
        per_page = min(max(int(request.GET.get("per_page", 20)), 1), 100)
    except ValueError:
        per_page = 20
    try:
        page = max(int(request.GET.get("page", 1)), 1)
    except ValueError:
        page = 1
    total_pages = max(math.ceil(total / per_page), 1)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    rows = [_brief(b) for b in qs[start : start + per_page]]
    return JsonResponse(
        {
            "count": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
            "results": rows,
        }
    )


def bills_export(request):
    fmt = (request.GET.get("format") or "csv").lower()
    qs = _filter_bills(request)[:5000]
    fields = [
        "bill_id", "bill_no", "age", "title", "field", "topic_label",
        "vote_date", "vote_total", "vote_yes", "vote_no", "vote_abstain",
        "vote_absent", "yes_rate", "summary_short",
    ]
    rows = []
    for b in qs:
        rows.append(
            {
                "bill_id": b.bill_id,
                "bill_no": b.bill_no,
                "age": b.age,
                "title": b.title,
                "field": b.field,
                "topic_label": b.topic_label,
                "vote_date": b.vote_date.isoformat() if b.vote_date else "",
                "vote_total": b.vote_total,
                "vote_yes": b.vote_yes,
                "vote_no": b.vote_no,
                "vote_abstain": b.vote_abstain,
                "vote_absent": b.vote_absent,
                "yes_rate": b.yes_rate,
                "summary_short": b.summary_short,
            }
        )
    if fmt == "json":
        resp = JsonResponse({"count": len(rows), "fields": fields, "results": rows}, json_dumps_params={"ensure_ascii": False})
        resp["Content-Disposition"] = 'attachment; filename="policyradar_bills.json"'
        return resp
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="policyradar_bills.csv"'
    return resp


def bill_detail_api(request, bill_id):
    bill = get_object_or_404(Bill, pk=bill_id)
    sims = (
        BillSimilarity.objects.filter(bill=bill)
        .select_related("similar")
        .order_by("-score")[:12]
    )
    similar = []
    seen = {bill.bill_id}
    for s in sims:
        b = s.similar
        if b.bill_id in seen:
            continue
        seen.add(b.bill_id)
        d = _brief(b)
        d["score"] = round(s.score, 4)
        similar.append(d)

    same_topic = []
    if bill.tfidf_topic is not None:
        for b in (
            Bill.objects.filter(analyzed=True, tfidf_topic=bill.tfidf_topic)
            .exclude(bill_id__in=list(seen))
            .order_by("-vote_total", "-vote_date")[:6]
        ):
            same_topic.append(_brief(b))
            seen.add(b.bill_id)

    same_field = []
    if bill.field:
        for b in (
            Bill.objects.filter(analyzed=True, field=bill.field)
            .exclude(bill_id__in=list(seen))
            .order_by("-vote_total", "-vote_date")[:6]
        ):
            same_field.append(_brief(b))
            seen.add(b.bill_id)

    # party vote breakdown with party seats for the bill's assembly age
    seats = {
        r.party: r.seats for r in PartyVoteStat.objects.filter(age=bill.age)
    }
    party_votes = []
    for pv in BillPartyVote.objects.filter(bill=bill).order_by("-yes"):
        total = pv.yes + pv.no + pv.abstain + pv.absent
        party_votes.append(
            {
                "party": pv.party,
                "color": pv.color,
                "seats": seats.get(pv.party, 0),
                "yes": pv.yes,
                "no": pv.no,
                "abstain": pv.abstain,
                "absent": pv.absent,
                "total": total,
                "yes_share": round(pv.yes / total * 100, 1) if total else None,
            }
        )

    year_rows = (
        Bill.objects.filter(analyzed=True, vote_year__isnull=False)
        .values("vote_year")
        .annotate(c=Count("bill_id"))
        .order_by("vote_year")
    )
    years = [{"year": int(r["vote_year"]), "count": r["c"]} for r in year_rows]

    models = load_json("topic_models.json") or {}
    model12 = models.get("12") or {}
    topic_info = None
    if bill.tfidf_topic is not None and model12.get("topics"):
        topics = model12["topics"]
        if 0 <= bill.tfidf_topic < len(topics):
            t = topics[bill.tfidf_topic]
            topic_info = {
                "id": t["id"],
                "label": t["label"],
                "terms": t["centroid_terms"][:8],
                "size": t["size"],
                "share": t["share"],
            }

    keywords = [k.strip() for k in (bill.topic_label or "").split(",") if k.strip()]
    data = _brief(bill)
    data.update(
        {
            "url": bill.url,
            "topic_gemini": bill.topic_gemini,
            "cluster": bill.cluster,
            "cluster_keywords": bill.cluster_keywords,
            "cleaned": bill.cleaned,
            "summary_long": bill.summary_long,
            "full_text": bill.full_text[:6000],
            "key_text": bill.key_text[:2000],
            "similar": similar,
            "same_topic": same_topic,
            "same_field": same_field,
            "party_votes": party_votes,
            "years": years,
            "topic_info": topic_info,
            "keywords": keywords,
        }
    )
    return JsonResponse(data)


def models_count():
    return Count("bill_id")


def network_api(request):
    field = (request.GET.get("field") or "all").strip()
    topic = request.GET.get("topic", "all")
    q = (request.GET.get("q") or "").strip()
    try:
        limit = min(max(int(request.GET.get("limit", 720)), 50), 1500)
    except ValueError:
        limit = 720

    base = Bill.objects.filter(analyzed=True)
    if field and field != "all":
        base = base.filter(field=field)
    if topic.isdigit():
        base = base.filter(tfidf_topic=int(topic))
    if q:
        base = base.filter(Q(title__icontains=q) | Q(topic_label__icontains=q))
    matched_total = base.count()

    unfiltered = (not field or field == "all") and topic in ("all", "") and not q
    chosen = []
    if unfiltered:
        # balanced selection across the 12 TF-IDF topics: most central bills first
        topics = list(
            base.exclude(tfidf_topic__isnull=True).order_by().values_list("tfidf_topic", flat=True).distinct()
        )
        quota = max(limit // max(len(topics), 1), 8)
        for t in topics:
            chosen.extend(list(base.filter(tfidf_topic=t).order_by("-sim_strength")[:quota]))
        if len(chosen) < limit:
            extra_ids = {b.bill_id for b in chosen}
            for b in base.exclude(bill_id__in=extra_ids).order_by("-sim_strength")[: limit - len(chosen)]:
                chosen.append(b)
    else:
        chosen = list(base.order_by("-sim_strength")[:limit])
        if q and len(chosen) < 120:
            # expand with the strongest similarity neighbours of the matches
            seed_ids = [b.bill_id for b in chosen]
            nb_ids = list(
                BillSimilarity.objects.filter(bill_id__in=seed_ids)
                .order_by("-score")
                .values_list("similar_id", flat=True)[: limit * 3]
            )
            have = set(seed_ids)
            add_ids = [i for i in nb_ids if i not in have][: limit - len(chosen)]
            if add_ids:
                for b in Bill.objects.filter(bill_id__in=add_ids).order_by("-sim_strength"):
                    chosen.append(b)

    nodes = []
    idx = {}
    for i, b in enumerate(chosen):
        idx[b.bill_id] = i
        nodes.append(
            {
                "i": i,
                "id": b.bill_id,
                "title": b.title,
                "short": b.normalized_title or b.title,
                "field": b.field,
                "topic": b.tfidf_topic if b.tfidf_topic is not None else 0,
                "age": b.age,
                "year": b.vote_year,
                "yes_rate": b.yes_rate,
                "votes": b.vote_total,
                "deg": round(float(b.sim_strength or 0.0), 3),
                "label": " · ".join([k.strip() for k in (b.topic_label or "").split(",")[:2]]),
            }
        )

    ids = list(idx.keys())
    edge_best: dict[tuple, float] = {}
    for a, b, s in (
        BillSimilarity.objects.filter(bill_id__in=ids, similar_id__in=ids, score__gte=0.12)
        .values_list("bill_id", "similar_id", "score")
    ):
        if a in idx and b in idx and a != b:
            key = (idx[a], idx[b]) if idx[a] < idx[b] else (idx[b], idx[a])
            if s > edge_best.get(key, 0):
                edge_best[key] = s
    links = [
        {"source": a, "target": b, "score": round(float(s), 4)}
        for (a, b), s in edge_best.items()
    ]
    links.sort(key=lambda l: -l["score"])
    links = links[: max(limit * 6, 2000)]

    fields = (
        Bill.objects.filter(analyzed=True)
        .values("field").annotate(c=models_count()).order_by("-c")
    )
    return JsonResponse(
        {
            "nodes": nodes,
            "links": links,
            "meta": {
                "matched": matched_total,
                "shown": len(nodes),
                "links": len(links),
                "field": field,
                "topic": topic,
                "q": q,
                "min_edge": 0.12,
                "k": 12,
            },
            "fields": [{"field": r["field"], "count": r["c"]} for r in fields],
        }
    )


def topics_api(request):
    k_raw = request.GET.get("k", "12")
    models = load_json("topic_models.json") or {}
    if not models:
        return JsonResponse({"error": "analytics artifacts not built"}, status=503)
    if k_raw not in models:
        return JsonResponse(
            {"error": f"k={k_raw} model not pre-computed", "available": sorted(map(int, models.keys()))},
            status=404,
        )
    model = dict(models[k_raw])
    # keep the payload light for the map: bill_ids are served by the topic bills API.
    # Build NEW topic dicts so the lru-cached model keeps its bill_ids intact.
    model["topics"] = [
        {k: v for k, v in t.items() if k != "bill_ids"} for t in model["topics"]
    ]
    return JsonResponse(model)


def topic_bills_api(request, k, topic_id):
    models = load_json("topic_models.json") or {}
    model = models.get(str(k))
    if not model:
        raise Http404("topic model not found")
    topics = model.get("topics", [])
    if topic_id < 1 or topic_id > len(topics):
        raise Http404("topic not found")
    topic = topics[topic_id - 1]
    ids = topic.get("bill_ids", [])
    bills = Bill.objects.in_bulk(ids)
    rows = []
    for bid in ids:
        b = bills.get(bid)
        if b:
            rows.append(_brief(b))
    rows.sort(key=lambda r: (r["vote_date"] or ""), reverse=True)
    return JsonResponse(
        {
            "k": k,
            "topic_id": topic_id,
            "label": topic.get("label"),
            "centroid_terms": topic.get("centroid_terms"),
            "share": topic.get("share"),
            "count": len(rows),
            "results": rows[:200],
        }
    )


def trends_api(request):
    data = load_json("trends.json")
    if not data:
        return JsonResponse({"error": "trends.json not built"}, status=503)
    return JsonResponse(data)


def trend_keyword_api(request):
    kw = (request.GET.get("kw") or "").strip()
    if not kw or len(kw) > 40:
        return JsonResponse({"error": "kw parameter required"}, status=400)
    trends = load_json("trends.json") or {}
    stats = next((k for k in trends.get("keywords", []) if k["term"] == kw), None)
    qs = (
        Bill.objects.filter(analyzed=True)
        .filter(Q(title__icontains=kw) | Q(key_text__icontains=kw) | Q(topic_label__icontains=kw))
        .order_by("-vote_date", "-vote_total")
    )
    total = qs.count()
    rows = [_brief(b) for b in qs[:60]]
    return JsonResponse(
        {"keyword": kw, "stats": stats, "count": total, "results": rows}
    )
