#!/usr/bin/env python
"""대한민국 국회 의안정보 OpenAPI 수집기 (clean-up & extension of laws-radar collectors).

`kgs3770/laws-radar`의 `_01_save_bill_ids/save_bill_ids.py`와
`_02_result_vote/result_vote_crawling.py`를 하나의 CLI로 정리하고,
페이징·재시도·속도 제한·CSV 저장을 보강한 버전입니다.

Endpoints used (same as the verified laws-radar scripts):
  - 의안 접수 목록 : https://open.assembly.go.kr/portal/openapi/BILLRCP
  - 본회의 표결 결과: https://open.assembly.go.kr/portal/openapi/nojepdqqaweusdfbi

API key: 환경변수 `ASSEMBLY_API_KEY` (또는 기존 이름 `VOTE_API`) · .env 파일 지원.
무료 키 발급: https://open.assembly.go.kr/portal/openapi/main/openApiKey.do

Examples
--------
    # 제22대 가결(원안/수정가결) 의안 ID 수집 → CSV
    python collectors/assembly_api.py passed-ids --age 22 --out data/updates/passed_bill_ids_22.csv

    # 수집한 의안 ID로 본회의 표결 기록 수집 → CSV
    python collectors/assembly_api.py votes --age 22 \
        --ids-csv data/updates/passed_bill_ids_22.csv --out data/updates/vote_results_22.csv

    # 표결 기록까지 한 번에
    python collectors/assembly_api.py collect --age 22 --out-dir data/updates
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
import random
import time
from pathlib import Path
from typing import Iterable, Iterator

import requests

try:  # optional
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass

log = logging.getLogger("assembly_api")

BILL_LIST_URL = "https://open.assembly.go.kr/portal/openapi/BILLRCP"
VOTE_RESULT_URL = "https://open.assembly.go.kr/portal/openapi/nojepdqqaweusdfbi"
PASSED_RESULTS = {"수정가결", "원안가결"}
BILL_LIST_PAGE_SIZE = 400
VOTE_PAGE_SIZE = 400


class AssemblyAPIError(RuntimeError):
    pass


def get_api_key() -> str:
    key = os.environ.get("ASSEMBLY_API_KEY") or os.environ.get("VOTE_API")
    if not key:
        raise AssemblyAPIError(
            "국회 OpenAPI 키가 없습니다. 환경변수 ASSEMBLY_API_KEY (또는 VOTE_API)를 설정하세요.\n"
            "발급: https://open.assembly.go.kr/portal/openapi/main/openApiKey.do"
        )
    return key


def _request_json(session: requests.Session, url: str, params: dict, retries: int = 3, timeout: int = 20) -> dict:
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, params=params, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            wait = min(2 ** attempt + random.random(), 8)
            log.warning("요청 실패 (%s/%s): %s — %.1fs 후 재시도", attempt, retries, exc, wait)
            time.sleep(wait)
    raise AssemblyAPIError(f"요청이 {retries}회 실패했습니다: {last_exc}")


# ---------------------------------------------------------------------------
# 1) 의안 접수 목록 → 가결 의안 ID
# ---------------------------------------------------------------------------
def fetch_bill_list(eraco: str, session: requests.Session | None = None, page_size: int = BILL_LIST_PAGE_SIZE) -> list[dict]:
    """제{eraco}대 의안 접수 목록 전체를 페이징해 반환한다."""
    session = session or requests.Session()
    params = {
        "KEY": get_api_key(), "Type": "json", "pIndex": 1, "pSize": page_size, "ERACO": f"제{eraco}대",
    }
    first = _request_json(session, BILL_LIST_URL, params)
    if "BILLRCP" not in first:
        raise AssemblyAPIError(f"BILLRCP 응답 오류: {str(first)[:300]}")
    head = first["BILLRCP"][0]["head"]
    total = int(head[0]["list_total_count"])
    pages = (total + page_size - 1) // page_size
    log.info("제%s대 의안 총 %s건, %s페이지", eraco, f"{total:,}", pages)

    rows: list[dict] = list(first["BILLRCP"][1].get("row", []) if len(first["BILLRCP"]) > 1 else [])
    for page in range(2, pages + 1):
        params["pIndex"] = page
        data = _request_json(session, BILL_LIST_URL, params)
        if len(data.get("BILLRCP", [])) < 2:
            log.warning("페이지 %s 데이터 없음", page)
            continue
        rows.extend(data["BILLRCP"][1].get("row", []))
        log.info("페이지 %s/%s · 누적 %s건", page, pages, f"{len(rows):,}")
        time.sleep(random.uniform(0.15, 0.35))
    return rows


def extract_passed_bill_ids(rows: Iterable[dict]) -> list[str]:
    """PROC_RSLT가 원안가결·수정가결인 의안의 BILL_ID만 중복 제거해 반환."""
    ids: list[str] = []
    seen: set[str] = set()
    for row in rows:
        bid = row.get("BILL_ID")
        if bid and row.get("PROC_RSLT") in PASSED_RESULTS and bid not in seen:
            seen.add(bid)
            ids.append(bid)
    return ids


# ---------------------------------------------------------------------------
# 2) 본회의 표결 결과
# ---------------------------------------------------------------------------
def fetch_vote_results(bill_id: str, eraco: str, session: requests.Session | None = None) -> list[dict]:
    """단일 의안의 본회의 표결 결과(의원별 row)를 반환한다."""
    session = session or requests.Session()
    params = {
        "KEY": get_api_key(), "Type": "json", "pIndex": 1, "pSize": VOTE_PAGE_SIZE,
        "BILL_ID": bill_id, "AGE": eraco,
    }
    data = _request_json(session, VOTE_RESULT_URL, params)
    return data.get("nojepdqqaweusdfbi", [None, {}])[1].get("row", [])


def collect_vote_results(
    bill_ids: Iterable[str], eraco: str, delay_range: tuple[float, float] = (0.2, 0.5)
) -> list[dict]:
    session = requests.Session()
    all_votes: list[dict] = []
    ids = list(bill_ids)
    for i, bill_id in enumerate(ids, 1):
        try:
            rows = fetch_vote_results(bill_id, eraco, session)
        except AssemblyAPIError as exc:
            log.error("[%s/%s] %s 표결 수집 실패: %s", i, len(ids), bill_id, exc)
            continue
        all_votes.extend(rows)
        if i % 50 == 0:
            log.info("[%s/%s] 표결 기록 누적 %s건", i, len(ids), f"{len(all_votes):,}")
        time.sleep(random.uniform(*delay_range))
    return all_votes


# ---------------------------------------------------------------------------
# 3) CSV helpers
# ---------------------------------------------------------------------------
def read_bill_ids_csv(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [row["bill_id"] for row in reader if row.get("bill_id")]


def write_rows_csv(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    cols = columns or list(rows[0].keys())
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_bill_ids_csv(path: Path, bill_ids: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["bill_id"])
        for bid in bill_ids:
            writer.writerow([bid])


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cmd_passed_ids(args):
    rows = fetch_bill_list(args.age)
    ids = extract_passed_bill_ids(rows)
    write_bill_ids_csv(Path(args.out), ids)
    log.info("가결 의안 ID %s건 저장: %s", f"{len(ids):,}", args.out)


def _cmd_votes(args):
    ids = read_bill_ids_csv(Path(args.ids_csv))
    log.info("의안 ID %s건 로드: %s", f"{len(ids):,}", args.ids_csv)
    rows = collect_vote_results(ids, args.age)
    columns = ["AGE", "MONA_CD", "BILL_ID", "BILL_NO", "RESULT_VOTE_MOD", "VOTE_DATE"]
    if rows:
        columns = [c for c in columns if c in rows[0]] + [c for c in rows[0] if c not in columns]
    write_rows_csv(Path(args.out), rows, columns)
    log.info("표결 기록 %s건 저장: %s", f"{len(rows):,}", args.out)


def _cmd_collect(args):
    out_dir = Path(args.out_dir)
    rows = fetch_bill_list(args.age)
    ids = extract_passed_bill_ids(rows)
    ids_path = out_dir / f"passed_bill_ids_{args.age}.csv"
    write_bill_ids_csv(ids_path, ids)
    log.info("가결 의안 ID %s건 저장: %s", f"{len(ids):,}", ids_path)
    votes = collect_vote_results(ids, args.age)
    votes_path = out_dir / f"vote_results_{args.age}.csv"
    write_rows_csv(votes_path, votes)
    log.info("표결 기록 %s건 저장: %s", f"{len(votes):,}", votes_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="국회 의안정보 OpenAPI 수집기 (PolicyRadar)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p1 = sub.add_parser("passed-ids", help="의안 접수 목록에서 가결 의안 ID만 추출")
    p1.add_argument("--age", required=True, help="대수 (예: 22)")
    p1.add_argument("--out", required=True, help="출력 CSV 경로")
    p1.set_defaults(func=_cmd_passed_ids)

    p2 = sub.add_parser("votes", help="의안 ID 목록으로 본회의 표결 결과 수집")
    p2.add_argument("--age", required=True)
    p2.add_argument("--ids-csv", required=True)
    p2.add_argument("--out", required=True)
    p2.set_defaults(func=_cmd_votes)

    p3 = sub.add_parser("collect", help="가결 ID + 표결 결과를 한 번에 수집")
    p3.add_argument("--age", required=True)
    p3.add_argument("--out-dir", default="data/updates")
    p3.set_defaults(func=_cmd_collect)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
