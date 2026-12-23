"""Page views for PolicyRadar."""
from __future__ import annotations

import json

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.safestring import mark_safe

from .api import _filter_bills
from .fields import FIELD_NAMES
from .md import md_to_html
from .models import Bill
from .stats import load_json


def _nav_context(active: str) -> dict:
    return {"active": active}


def dashboard(request):
    ctx = _nav_context("dashboard")
    ctx["page_title"] = "한눈에 보는 정책 통계"
    return render(request, "radar/dashboard.html", ctx)


def network(request):
    ctx = _nav_context("network")
    ctx["page_title"] = "정책 네트워크 그래프"
    recent = (
        Bill.objects.filter(analyzed=True)
        .values("field")
        .annotate(c=Count("bill_id"))
        .order_by("-c")
    )
    ctx["fields_options"] = [r["field"] for r in recent if r["field"]]
    ctx["topic_count"] = 12
    return render(request, "radar/network.html", ctx)


def topics(request):
    models = load_json("topic_models.json") or {}
    ctx = _nav_context("topics")
    ctx["page_title"] = "토픽 모델링 결과 시각화"
    ctx["available_ks"] = sorted(int(k) for k in models.keys()) or [12]
    ctx["default_k"] = 12 if "12" in models else (ctx["available_ks"][0] if ctx["available_ks"] else 12)
    return render(request, "radar/topics.html", ctx)


def trends(request):
    ctx = _nav_context("trends")
    ctx["page_title"] = "정책 이슈 변화 분석"
    data = load_json("trends.json") or {}
    ctx["trends_json"] = mark_safe(json.dumps(data, ensure_ascii=False))
    ctx["has_data"] = bool(data)
    return render(request, "radar/trends.html", ctx)


def report_view(request):
    path = settings.REPORT_PATH
    md = path.read_text(encoding="utf-8") if path.exists() else "# 보고서가 아직 생성되지 않았습니다.\n\n`python scripts/build_analytics.py` 를 먼저 실행하세요."
    ctx = _nav_context("trends")
    ctx["page_title"] = "정책 키워드 변화 분석 보고서"
    ctx["report_html"] = mark_safe(md_to_html(md))
    ctx["report_md"] = md
    return render(request, "radar/report.html", ctx)


def report_download(request):
    path = settings.REPORT_PATH
    if not path.exists():
        raise Http404("report not found")
    resp = HttpResponse(path.read_text(encoding="utf-8"), content_type="text/markdown; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="policy_trend_report.md"'
    return resp


def bills(request):
    qs = _filter_bills(request)
    total = qs.count()
    try:
        per_page = min(max(int(request.GET.get("per_page", 20)), 1), 100)
    except ValueError:
        per_page = 20
    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    params = request.GET.copy()
    params.pop("page", None)
    base_qs = params.urlencode()

    ctx = _nav_context("bills")
    ctx["page_title"] = "법안 탐색"
    ctx["page_obj"] = page_obj
    ctx["total"] = total
    ctx["fields"] = FIELD_NAMES
    ctx["years"] = list(
        Bill.objects.filter(vote_year__isnull=False)
        .values_list("vote_year", flat=True).distinct().order_by("vote_year")
    )
    ctx["query"] = request.GET.get("q", "")
    ctx["sel_field"] = request.GET.get("field", "all")
    ctx["sel_age"] = request.GET.get("age", "")
    ctx["sel_year"] = request.GET.get("year", "")
    ctx["sel_sort"] = request.GET.get("sort", "date")
    ctx["sel_analyzed"] = request.GET.get("analyzed", "1")
    ctx["base_qs"] = base_qs
    ctx["querystring"] = base_qs
    ctx["page_range"] = list(paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1))
    return render(request, "radar/bills.html", ctx)


def bill_detail(request, bill_id):
    bill = get_object_or_404(Bill, pk=bill_id)
    ctx = _nav_context("bills")
    ctx["page_title"] = bill.title or "법안 상세"
    ctx["bill"] = bill
    ctx["bill_json"] = mark_safe(json.dumps({"bill_id": bill.bill_id}, ensure_ascii=False))
    return render(request, "radar/bill_detail.html", ctx)
