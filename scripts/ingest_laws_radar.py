#!/usr/bin/env python
"""ETL: load the real National Assembly dataset of `kgs3770/laws-radar` into
PolicyRadar's SQLite database.

Source files actually used (paths relative to the laws-radar checkout):

  _01_save_bill_ids/data/passed_bill_ids_{20,21,22}.csv   (8,023 passed bills)
  _02_result_vote/data/vote_results_{20,21,22}.csv        (2,155,210 roll-call records)
  _04_keyword_clustering/data/keyword_gemini.csv          (6,542 bill keyword/topic texts)
  preprocessing/geovote/data/merged_bill_data_labeled.csv (summaries, clusters)
  preprocessing/geovote/data/vote.csv                      (member-level roll-call)
  preprocessing/geovote/data/member.csv                    (members + party)
  preprocessing/geovote/data/party_color.csv               (party colours)
  preprocessing/bill_summary/data/bill_summary{20,21,22}.csv (official summaries)
  preprocessing/billview/filter/bill_filtered_final.csv    (proposal reason text)

Not used: `preprocessing/bill_summary/PDF_summary/*.csv` — its 의안번호 values
do not match BILL_NO (only 1 of 578 rows matched), so it is left out and the
mismatch is recorded in the ETL report instead of being joined incorrectly.

Usage:
    python scripts/ingest_laws_radar.py --source ../laws-radar-ref
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "policyradar.settings")
django.setup()

from django.conf import settings  # noqa: E402
from django.db import transaction  # noqa: E402

from radar.fields import classify_field  # noqa: E402
from radar.models import (  # noqa: E402
    Bill,
    BillPartyVote,
    Member,
    Party,
    PartyVoteStat,
)

AGES = [20, 21, 22]
BILL_DETAIL_URL = "https://likms.assembly.go.kr/bill/billDetail.do?billId={bill_id}"


def log(msg: str) -> None:
    print(f"[ingest {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def ensure_source(source: Path) -> Path:
    if (source / "_01_save_bill_ids").exists():
        return source
    log(f"laws-radar checkout not found at {source}; cloning from GitHub ...")
    source.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "--depth", "1", "https://github.com/kgs3770/laws-radar.git", str(source)],
        check=True,
    )
    return source


def _read_csv(path: Path, **kw) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required source file missing: {path}")
    return pd.read_csv(path, low_memory=False, **kw)


def load_passed_ids(src: Path) -> pd.DataFrame:
    frames = []
    for age in AGES:
        df = _read_csv(src / "_01_save_bill_ids" / "data" / f"passed_bill_ids_{age}.csv")
        df["age"] = age
        frames.append(df[["bill_id", "age"]])
    out = pd.concat(frames, ignore_index=True).drop_duplicates("bill_id")
    return out


def load_vote_agg(src: Path) -> pd.DataFrame:
    frames = []
    for age in AGES:
        df = _read_csv(
            src / "_02_result_vote" / "data" / f"vote_results_{age}.csv",
            usecols=["AGE", "BILL_ID", "RESULT_VOTE_MOD", "VOTE_DATE"],
        )
        frames.append(df)
    votes = pd.concat(frames, ignore_index=True)
    votes["VOTE_DATE"] = votes["VOTE_DATE"].astype(str).str.replace(" ", "")
    votes["vote_date"] = pd.to_datetime(votes["VOTE_DATE"].str[:8], format="%Y%m%d", errors="coerce")

    agg = votes.groupby(["BILL_ID", "RESULT_VOTE_MOD"]).size().unstack(fill_value=0)
    for col in ["찬성", "반대", "기권", "불참"]:
        if col not in agg.columns:
            agg[col] = 0
    agg = agg[["찬성", "반대", "기권", "불참"]]
    dates = votes.groupby("BILL_ID")["vote_date"].min()
    agg = agg.join(dates).reset_index()
    agg = agg.rename(
        columns={
            "BILL_ID": "bill_id",
            "찬성": "vote_yes",
            "반대": "vote_no",
            "기권": "vote_abstain",
            "불참": "vote_absent",
        }
    )
    agg["vote_total"] = agg[["vote_yes", "vote_no", "vote_abstain", "vote_absent"]].sum(axis=1)
    return agg


def load_text_sources(src: Path) -> pd.DataFrame:
    kg = _read_csv(src / "_04_keyword_clustering" / "data" / "keyword_gemini.csv")
    kg = kg.rename(
        columns={
            "title": "title",
            "bill_number": "bill_no",
            "content": "key_text",
            "topic": "topic_gemini",
            "topic_label": "topic_label",
        }
    )
    ml = _read_csv(
        src / "preprocessing" / "geovote" / "data" / "merged_bill_data_labeled.csv",
        usecols=["bill_id", "cleaned", "summary", "cluster", "cluster_keyword"],
    )
    df = kg.merge(ml, on="bill_id", how="left")

    # Official longer summaries (url includes billId)
    bs_frames = []
    for age in AGES:
        bs = _read_csv(src / "preprocessing" / "bill_summary" / "data" / f"bill_summary{age}.csv")
        bs["bill_id"] = bs["url"].str.extract(r"billId=([^&]+)")
        bs = bs.dropna(subset=["bill_id"]).drop_duplicates("bill_id")
        bs_frames.append(bs[["bill_id", "summary"]])
    bs = pd.concat(bs_frames, ignore_index=True)
    df = df.merge(bs.rename(columns={"summary": "summary_long"}), on="bill_id", how="left")

    # Proposal-reason / full text
    ft = _read_csv(
        src / "preprocessing" / "billview" / "filter" / "bill_filtered_final.csv",
        usecols=["bill_id", "content"],
    ).drop_duplicates("bill_id")
    df = df.merge(ft.rename(columns={"content": "full_text"}), on="bill_id", how="left")
    return df


def build_bill_rows(passed: pd.DataFrame, votes: pd.DataFrame, text_df: pd.DataFrame) -> list[Bill]:
    vmap = votes.set_index("bill_id").to_dict("index")
    tmap = text_df.set_index("bill_id").to_dict("index")

    rows: list[Bill] = []
    for rec in passed.itertuples(index=False):
        bid = rec.bill_id
        v = vmap.get(bid, {})
        t = tmap.get(bid, {})
        vd = v.get("vote_date")
        if pd.isna(vd):
            vd = None
        elif hasattr(vd, "date"):
            vd = vd.date()
        vdate = vd

        title = (t.get("title") or "") if t else ""
        key_text = (t.get("key_text") or "") if t else ""
        topic_label = (t.get("topic_label") or "") if t else ""
        summary_short = (t.get("summary") or "") if t else ""
        summary_long = (t.get("summary_long") or "") if t else ""
        if not summary_long:
            summary_long = summary_short
        analyzed = bool(t)
        field = classify_field(title, topic_label, key_text) if analyzed else ""

        rows.append(
            Bill(
                bill_id=bid,
                bill_no=int(t["bill_no"]) if t and pd.notna(t.get("bill_no")) else None,
                age=int(rec.age),
                title=title[:300],
                passed=True,
                analyzed=analyzed,
                field=field[:40],
                topic_gemini=int(t["topic_gemini"]) if t and pd.notna(t.get("topic_gemini")) else None,
                topic_label=topic_label[:300],
                cluster=int(t["cluster"]) if t and pd.notna(t.get("cluster")) else None,
                cluster_keywords=str(t.get("cluster_keyword") or "")[:300],
                key_text=key_text,
                cleaned=str(t.get("cleaned") or ""),
                summary_short=summary_short,
                summary_long=summary_long,
                full_text=str(t.get("full_text") or ""),
                url=BILL_DETAIL_URL.format(bill_id=bid),
                vote_date=vdate,
                vote_year=vdate.year if vdate else None,
                vote_month=vdate.strftime("%Y-%m") if vdate else "",
                vote_total=int(v.get("vote_total", 0)),
                vote_yes=int(v.get("vote_yes", 0)),
                vote_no=int(v.get("vote_no", 0)),
                vote_abstain=int(v.get("vote_abstain", 0)),
                vote_absent=int(v.get("vote_absent", 0)),
            )
        )
    return rows


def load_members_and_votes(src: Path):
    member = _read_csv(src / "preprocessing" / "geovote" / "data" / "member.csv")
    votes = _read_csv(src / "preprocessing" / "geovote" / "data" / "vote.csv")
    pc = _read_csv(src / "preprocessing" / "geovote" / "data" / "party_color.csv")
    colors = dict(zip(pc["party"], pc["color"]))

    # Per-member aggregates
    mv = votes.groupby(["age", "member_id", "result"]).size().unstack(fill_value=0)
    for c in ["찬성", "반대", "기권", "불참"]:
        if c not in mv.columns:
            mv[c] = 0
    mv = mv[["찬성", "반대", "기권", "불참"]].reset_index()
    member = member.merge(mv, on=["age", "member_id"], how="left").fillna(
        {"찬성": 0, "반대": 0, "기권": 0, "불참": 0}
    )

    members = []
    for r in member.itertuples(index=False):
        members.append(
            Member(
                age=int(r.age),
                member_id=str(r.member_id),
                name=str(r.name),
                party=str(r.party or ""),
                district=str(r.SIDO_SGG or ""),
                gender=str(r.gender or ""),
                vote_total=int(r.찬성 + r.반대 + r.기권 + r.불참),
                vote_yes=int(r.찬성),
                vote_no=int(r.반대),
                vote_abstain=int(r.기권),
                vote_absent=int(r.불참),
            )
        )

    # Party aggregates per age (seats from member roster, votes from records)
    seats = member.groupby(["age", "party"]).size().rename("seats").reset_index()
    pv = votes.merge(member[["age", "member_id", "party"]], on=["age", "member_id"], how="left")
    pv = pv.groupby(["age", "party", "result"]).size().unstack(fill_value=0)
    for c in ["찬성", "반대", "기권", "불참"]:
        if c not in pv.columns:
            pv[c] = 0
    pv = pv[["찬성", "반대", "기권", "불참"]].reset_index()
    pstat_df = seats.merge(pv, on=["age", "party"], how="left").fillna(0)

    party_stats = []
    for r in pstat_df.itertuples(index=False):
        party_stats.append(
            PartyVoteStat(
                age=int(r.age),
                party=str(r.party),
                color=colors.get(str(r.party), "#888888"),
                seats=int(r.seats),
                vote_total=int(r.찬성 + r.반대 + r.기권 + r.불참),
                yes=int(r.찬성),
                no=int(r.반대),
                abstain=int(r.기권),
                absent=int(r.불참),
            )
        )
    return members, party_stats, pv, colors


def build_bill_party_votes(src: Path, pv: pd.DataFrame, bill_no_map: dict, colors: dict) -> list[BillPartyVote]:
    """pv: age, party, result columns -> pivot to (age, party) ... we need per bill."""
    votes = _read_csv(
        src / "preprocessing" / "geovote" / "data" / "vote.csv",
        usecols=["age", "member_id", "bill_number", "result"],
    )
    member = _read_csv(
        src / "preprocessing" / "geovote" / "data" / "member.csv",
        usecols=["age", "member_id", "party"],
    )
    votes = votes.merge(member, on=["age", "member_id"], how="left")
    votes["bill_id"] = votes["bill_number"].map(bill_no_map)
    votes = votes.dropna(subset=["bill_id"])
    g = (
        votes.groupby(["bill_id", "party", "result"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    for c in ["찬성", "반대", "기권", "불참"]:
        if c not in g.columns:
            g[c] = 0
    # party seat counts per age is not needed precisely here; store votes only
    out = []
    for r in g.itertuples(index=False):
        out.append(
            BillPartyVote(
                bill_id=str(r.bill_id),
                party=str(r.party),
                color=colors.get(str(r.party), "#888888"),
                yes=int(r.찬성),
                no=int(r.반대),
                abstain=int(r.기권),
                absent=int(r.불참),
            )
        )
    return out


@transaction.atomic
def reset_tables():
    for model in [BillPartyVote, PartyVoteStat, Member, Party, Bill]:
        model.objects.all().delete()


def run(source: Path):
    src = ensure_source(source)
    t0 = time.time()

    log("clearing tables ...")
    reset_tables()

    log("loading passed bill ids ...")
    passed = load_passed_ids(src)
    log(f"  passed bills: {len(passed):,}")

    log("aggregating roll-call results ...")
    votes = load_vote_agg(src)
    log(f"  bills with roll-call records: {len(votes):,} / records: {int(votes.vote_total.sum()):,}")

    log("loading text sources (Gemini keywords, summaries, proposal text) ...")
    text_df = load_text_sources(src)
    log(f"  analysed bills (keyword_gemini): {len(text_df):,}")

    log("building bills ...")
    bill_rows = build_bill_rows(passed, votes, text_df)
    Bill.objects.bulk_create(bill_rows, batch_size=500)
    log(f"  Bill rows inserted: {Bill.objects.count():,}")

    log("loading members, party stats, per-bill party votes ...")
    members, party_stats, pv, colors = load_members_and_votes(src)
    for name, color in colors.items():
        Party.objects.update_or_create(name=name, defaults={"color": color})
    Member.objects.bulk_create(members, batch_size=500)
    PartyVoteStat.objects.bulk_create(party_stats, batch_size=200)

    # bill_number -> bill_id straight from vote_results (exact mapping)
    vr = []
    for age in AGES:
        d = _read_csv(
            src / "_02_result_vote" / "data" / f"vote_results_{age}.csv",
            usecols=["BILL_ID", "BILL_NO"],
        ).drop_duplicates("BILL_ID")
        vr.append(d)
    vr = pd.concat(vr, ignore_index=True)
    bill_no_map = dict(zip(vr["BILL_NO"].astype("int64"), vr["BILL_ID"]))

    bpv = build_bill_party_votes(src, pv, bill_no_map, colors)
    BillPartyVote.objects.bulk_create(bpv, batch_size=1000)
    log(f"  Member={Member.objects.count():,} PartyVoteStat={PartyVoteStat.objects.count():,} BillPartyVote={BillPartyVote.objects.count():,}")

    # ------------------------------------------------ ETL report
    from django.db.models import Sum

    total_bills = Bill.objects.count()
    analyzed = Bill.objects.filter(analyzed=True).count()
    voted = Bill.objects.filter(vote_total__gt=0).count()
    sums = Bill.objects.aggregate(
        records=Sum("vote_total"), yes=Sum("vote_yes"), no=Sum("vote_no"),
        abstain=Sum("vote_abstain"), absent=Sum("vote_absent"),
    )
    by_age = {}
    for age in AGES:
        agg_a = Bill.objects.filter(age=age).aggregate(
            records=Sum("vote_total"), yes=Sum("vote_yes"),
        )
        by_age[str(age)] = {
            "passed_bills": Bill.objects.filter(age=age).count(),
            "voted_bills": Bill.objects.filter(age=age, vote_total__gt=0).count(),
            "analyzed_bills": Bill.objects.filter(age=age, analyzed=True).count(),
            "vote_records": int(agg_a["records"] or 0),
            "yes": int(agg_a["yes"] or 0),
        }
    report = {
        "generated_by": "scripts/ingest_laws_radar.py",
        "source_repo": "https://github.com/kgs3770/laws-radar",
        "snapshot_date": settings.DATA_SNAPSHOT_DATE,
        "counts": {
            "passed_bills": total_bills,
            "voted_bills": voted,
            "analyzed_bills": analyzed,
            "vote_records": int(sums["records"] or 0),
            "vote_yes": int(sums["yes"] or 0),
            "vote_no": int(sums["no"] or 0),
            "vote_abstain": int(sums["abstain"] or 0),
            "vote_absent": int(sums["absent"] or 0),
            "members": Member.objects.count(),
            "party_vote_stats": PartyVoteStat.objects.count(),
            "bill_party_votes": BillPartyVote.objects.count(),
        },
        "by_age": by_age,
        "limitations": [
            "원본 데이터는 가결(원안/수정가결) 법률안만 포함한다. 전체 발의 법안 목록이 없어 '발의 대비 가결률'은 제공하지 않는다.",
            "법안별 소관위원회 컬럼이 원본에 없어, 키워드 사전 기반 16개 '정책 분야'(자체 분류)로 대체한다.",
            "8,023건 중 6,542건(81.5%)만 키워드/요약 텍스트가 있다. 나머지는 의안번호·대수·표결 결과만 있다.",
            "22대 데이터는 최종 표결일 2025-05-01 까지만 수록되어 있다.",
            "preprocessing/bill_summary/PDF_summary/*.csv 는 의안번호가 BILL_NO와 일치하지 않아(578건 중 1건) 사용하지 않았다.",
        ],
        "elapsed_sec": round(time.time() - t0, 1),
    }
    out = Path(settings.DATA_DIR) / "etl_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"ETL report written: {out}")
    log(json.dumps(report["counts"], ensure_ascii=False))
    return report


def main():
    parser = argparse.ArgumentParser(description="Ingest laws-radar CSV data into PolicyRadar SQLite")
    parser.add_argument(
        "--source",
        default=os.environ.get("LAWS_RADAR_DIR", str(ROOT.parent / "laws-radar-ref")),
        help="Path to a laws-radar checkout (cloned automatically when missing)",
    )
    args = parser.parse_args()
    run(Path(args.source).resolve())


if __name__ == "__main__":
    main()
