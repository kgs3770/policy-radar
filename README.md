# PolicyRadar — 국회 의안 데이터 정책 분석 플랫폼

[![CI](https://github.com/kgs3770/policy-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/kgs3770/policy-radar/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.1%2B-092E20?logo=django&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-TF--IDF%20%2B%20KMeans%20%2B%20MDS-F7931E?logo=scikitlearn&logoColor=white)

> 대한민국 국회 **제20·21·22대 가결 법률안 8,023건**과 **본회의 표결 기록 2,155,210건**을
> ETL → TF-IDF → K-Means → MDS → 인터랙티브 시각화까지 한 파이프라인으로 분석하는 풀스택 정책 데이터 플랫폼입니다.
> 기존 [`kgs3770/laws-radar`](https://github.com/kgs3770/laws-radar)의 실제 수집 데이터를 재사용해
> **패키지화된 Django 웹 서비스·API·재현 가능한 분석 파이프라인·자가 생성 보고서·CI**로 발전시켰습니다.

---

## 목차

1. [핵심 화면](#1-핵심-화면)
2. [주요 기능](#2-주요-기능)
3. [실제 데이터 규모](#3-실제-데이터-규모-원본-csv-집계값)
4. [기존 laws-radar 대비 발전 사항](#4-기존-laws-radar-대비-발전-사항)
5. [아키텍처](#5-아키텍처)
6. [로컬 원클릭 실행](#6-로컬-원클릭-실행)
7. [API 엔드포인트](#7-api-엔드포인트)
8. [테스트 · CI](#8-테스트--ci)
9. [프로젝트 구조](#9-프로젝트-구조)
10. [데이터 한계 및 윤리적 표기](#10-데이터-한계-및-윤리적-표기)
11. [직무 연계 포인트](#11-직무-연계-포인트)

---

## 1. 핵심 화면

### ① 한눈에 보는 정책 통계 대시보드 (`/`)
![대시보드](docs/screenshots/01_dashboard.png)

- 상단 4개 **메인 탭**(현재 대수 현황 / 역대 대수 비교 / 가결 법률안 TOP / 정책 분야·키워드)과 6개 **서브 탭**(요약 통계 / 표결 결과 / 정책 분야 / 정당별 표결 성향 / 연도별 추이 / TOP 법안)
- **KPI 타일 5종** · **대수별 가결 법률안 도넛/막대** · **반복 처리 법률안 TOP 5** · **표결 결과 세그먼트 토글 + 찬성률 게이지** · **정책 분야 드롭다운별 현황 게이지**
- 대수 필터(전체 / 제20대 / 제21대 / 제22대)를 바꾸면 모든 차트·표·게이지가 즉시 다시 계산됩니다.
- 모든 숫자는 원본 CSV 집계값이며, 차트에 마우스를 올리면 상세 툴팁이 표시됩니다.

### ② 다크 모드 인터랙티브 정책 네트워크 그래프 (`/network/`)
![정책 네트워크](docs/screenshots/02_network.png)

- **720개 법안 · 3,297개 연결**을 Canvas + `d3-force`로 렌더링 (토픽 12개 클러스터 균형 샘플링, 곡선 엣지, 네온 노드)
- 좌측 컨트롤: **분야 드롭다운 · 토픽 클러스터 드롭다운 · 법안명 검색 · 줌 슬라이더 · 관련도 임계값(엣지 필터) · 라벨 표시 수 · 호버 시 관련 법안 라벨 비율**
- 노드 클릭 → 연결 법안 하이라이트 + 하단 상세 패널(상세 화면 이동 링크, 관련 법안 상위 6개) / `← 이전` 히스토리 / `리셋`
- 연결은 **TF-IDF 코사인 유사도 상위 10 이웃**(65,307쌍, score ≥ 0.12)에서 계산됩니다.

### ③ 토픽 모델링 결과 시각화 — Intertopic Distance Map (`/topics/`)
![토픽 거리맵](docs/screenshots/03_topics.png)

- `pyLDAvis` 레이아웃을 재구성: **Jensen–Shannon 발산 → MDS 2D 거리맵**(좌) + **Top-30 관련 용어 막대그래프**(우)
- **토픽 수(k=8/12/16) 사전 계산 모델**을 `토픽 모델링 시작` 버튼으로 즉시 전환, `Selected Topic / Previous / Next / Clear Topic`, **λ(relevance) 슬라이더 0~1**
- `relevance(w|t) = λ·log p(w|t) + (1−λ)·log(p(w|t)/p(w))` 공식을 브라우저에서 실시간 재정렬
- 토픽 버블 클릭 → 해당 클러스터의 **실제 가결 법안 목록** 연동(법안 상세 이동)

### ④ 정책 이슈 변화 분석 + 자동 생성 보고서 (`/trends/`, `/report/`)
![이슈 변화 분석](docs/screenshots/04_trends_report.png)

- 키워드별 **연도별/월별 언급 추이**(라인차트, 최대 5개 키워드 비교), **급상승 키워드**(2023→2024, 1,000건당 언급률 정규화), **신규 등장 이슈**, **지속 증가 분야**
- 키워드 클릭 → 해당 키워드가 언급된 가결 법안 목록 필터링
- `scripts/build_analytics.py`가 **Markdown 보고서 `reports/policy_trend_report.md`**를 자동 생성 → 웹 뷰(`/report/`) + 다운로드(`/report/download/`)

### ⑤ 법안 탐색 & 방사형 레퍼런스 네트워크 (`/bills/`, `/bills/<bill_id>/`)
![법안 상세](docs/screenshots/05_bill_detail.png)

- 법안명·의안번호·키워드 검색, 정책 분야/대수/연도 필터, 정렬(최신·반대표·찬성표·찬성률·법안명), 페이지네이션, **CSV/JSON 내보내기**
- 상세 화면: 중앙에 선택 법안, 주변에 **유사 법안(코사인 유사도, 의안번호 라벨) · 동일 토픽 · 동일 정책 분야 · 정당별 표결 · 처리 연도(2016~2025) · 관련 키워드**를 방사형으로 연결
- 우측 패널 탭: **제안이유 원문 / 주요내용(요약·키워드·토픽) / 표결 요약(찬성·반대·기권·불참 + 정당별 구성 막대) / 유사 법안 추천**
- 좌측 패널: 범례, 관련도 임계값 필터, Export JSON/CSV, 국회 의안정보시스템 원문 링크
- (보조 화면) [법안 목록](docs/screenshots/06_bills_list.png) · [보고서 웹 뷰](docs/screenshots/07_report.png)

---

## 2. 주요 기능

| 영역 | 구현 내용 |
| --- | --- |
| **데이터 ETL** | `scripts/ingest_laws_radar.py` — laws-radar의 실제 CSV 12종을 읽어 SQLite(Django ORM)로 적재. 표결 집계(찬성/반대/기권/불참), 회원·정당·법안별 정당 표결까지 정규화 |
| **ETL 품질** | 적재 건수·결측·한계를 `data/etl_report.json`에 자동 기록. 매칭 실패한 `PDF_summary/*.csv`는 잘못 붙이지 않고 제외 사유를 남김 |
| **한국어 전처리** | 의존성 없는 정규표현식+조사/어미 스트리퍼 기본 탑재(`radar/nlp.py`), KoNLPy `Okt` 옵션 지원. 요약문 보일러플레이트("신설함", "개선함") 제거 후 클러스터 품질 2차 개선 |
| **토픽 모델링** | TF-IDF(4,000 어휘, sublinear TF) → **K-Means(k=8/12/16)** + **계층적 군집화(Agglomerative, cosine)** 옵션, Jensen–Shannon MDS 거리맵, 클러스터 대표 용어 |
| **유사도** | 6,542건 전체 쌍 코사인 유사도 상위 10 이웃 계산 → `BillSimilarity` 65,307행 (상세 방사형 그래프·네트워크 엣지·추천의 기반) |
| **트렌드** | 140개 키워드의 연도별(10년)·월별(2016-11~2025-05) 문서빈도, 급상승·신규 등장·분야 비중 변화 계산 |
| **대시보드** | 대수/분야 필터 즉시 반영, 6개 서브 뷰, D3 SVG 차트(도넛·게이지·스택바·라인·그룹바) |
| **네트워크** | Canvas 2D + d3-force, 히트 테스트, 드래그 팬·휠 줌, 라벨 충돌 회피, 임계값 필터, 상세 패널 |
| **API** | `/api/*` JSON·CSV 12개 엔드포인트 (아래 표) |
| **보고서** | `reports/policy_trend_report.md` 자동 생성(11개 섹션, 12개 표) + 웹 렌더러 + 다운로드 |
| **테스트/CI** | Django 테스트 14개 + pytest 15개(파이프라인 단위 테스트 + 실DB 무결성 테스트), GitHub Actions CI |

---

## 3. 실제 데이터 규모 (원본 CSV 집계값)

**데이터 기준일: 2025-05-01** (원본 수집분의 최종 본회의 표결일)

| 지표 | 전체 | 제20대 | 제21대 | 제22대 |
| --- | ---: | ---: | ---: | ---: |
| 가결 법률안 (`passed_bill_ids_*`) | **8,023** | 3,767 | 3,550 | 706 |
| 본회의 표결 법안 (`vote_results_*`) | **7,237** | 3,399 | 3,207 | 631 |
| 키워드·요약 분석 법안 (`keyword_gemini`) | **6,542** | 3,050 | 2,938 | 554 |
| 본회의 표결 기록(의원×법안) | **2,155,210** | 1,009,168 | 956,742 | 189,300 |
| 찬성 / 반대 / 기권 / 불참 | 1,491,211 / 15,576 / 40,698 / 607,725 | 657,040 / 5,214 / 18,285 / 328,629 | 684,168 / 7,784 / 19,917 / 244,873 | 150,003 / 2,578 / 2,496 / 34,223 |
| 찬성 비중 (찬성 ÷ 전체 표결 기록) | **69.19%** | 65.11% | 71.51% | 79.24% |
| 찬반 기준 찬성률 (찬성 ÷ (찬성+반대)) | **98.97%** | 99.21% | 98.88% | 98.31% |

추가 분석 산출물

| 산출물 | 수치 |
| --- | --- |
| TF-IDF 행렬 | 6,542 문서 × 4,000 어휘 · 187,192 비영(non-zero) |
| 토픽 모델 | K-Means k=12 (기본) — 최대 토픽 2,024건(30.9%, 교육·학교·학생), 최소 86건(1.3%, 벌금형·법정형) |
| 코사인 유사도 | 상위 10 이웃 65,307쌍 (0.12 ~ 1.00) |
| 정책 분야(자체 분류) | 16개 분야 — 복지·보건·의료 1,107 / 환경·에너지·기후 754 / 국토·건설·주택 626 / 법무·치안·시민권 452 / 조세·재정 449 … |
| 추적 키워드 | 140개 (최다 "위반" 741건, "과태료" 683건, "특별법" 565건 …) |
| 급상승 키워드(2023→2024) | 세입예산(+1.48), 과도(+1.32), 학생(+1.18), 재지정(+1.18), 국회법(+1.07) |
| 신규 등장 이슈(2022+) | 적용관계(2023, 21건), 국가유산(2023, 14건), 무형유산(2023, 13건), 전세사기(2023, 12건), 국채(2022, 7건) |
| 의원 / 정당 통계 | 의원 942명(대수별)·정당×대수 표결 집계 37행·법안×정당 표결 92,573행 |

---

## 4. 기존 `laws-radar` 대비 발전 사항

| 구분 | 기존 `laws-radar` | **PolicyRadar** |
| --- | --- | --- |
| 실행 형태 | 폴더별 스크립트·노트북 조각 (Django 설정 파일만 존재, 서비스 코드 없음) | 단일 **Django 프로젝트** — 뷰 8개 + API 12개 + 템플릿/정적 자산 완비 |
| 데이터 적재 | CSV를 단계별로 따로 생성 | **ETL 스크립트 1개**로 12종 CSV → SQLite 6개 테이블 정규화 + 품질 리포트 생성 |
| 재현성 | 수동 경로·파일명 변경 (`settings.py` 경로 불일치 다수) | **원클릭**: `bash scripts/run_all.sh` (laws-radar 자동 클론 → ETL → 분석 → 실행 안내) |
| 분석 엔진 | OpenAI/Gemini 키 필요(`keyword_gemini.py`), Java/KoNLPy 의존 | **API 키 없이 동작**: 한국어 경량 토크나이저 + TF-IDF + K-Means + MDS, KoNLPy는 선택 옵션 |
| 시각화 | 정적 PNG/차트 스크립트 | **인터랙티브 5개 화면** — D3 SVG 대시보드, 다크 Canvas 네트워크, pyLDAvis형 토픽 맵, 방사형 상세 네트워크 |
| 인사이트 | 키워드 군집 CSV | 급상승·신규 이슈·분야 비중 변화 + **자동 Markdown 보고서** |
| API/내보내기 | 없음 | JSON/CSV 내보내기 API, 필터·검색·페이지네이션 API |
| 품질 보증 | 없음 | Django 테스트 14 + pytest 15 (단위 + 실DB 무결성) + **GitHub Actions CI** |
| 데이터 정직성 | 일부 수치의 출처 불명 | 모든 수치에 원본 파일·기준일 명시, 매칭 실패 데이터는 제외 사유 기록, 한계를 UI·보고서·README에 표기 |

---

## 5. 아키텍처

```mermaid
flowchart LR
  subgraph Source["원본 데이터 (kgs3770/laws-radar)"]
    A1[passed_bill_ids 20/21/22<br/>8,023]
    A2[vote_results 20/21/22<br/>2,155,210 rows]
    A3[keyword_gemini.csv<br/>6,542]
    A4[merged_bill_data_labeled.csv]
    A5[bill_summary / bill_filtered_final.csv]
    A6[vote.csv + member.csv<br/>+ party_color.csv]
  end

  subgraph ETL["scripts/ingest_laws_radar.py"]
    E1[정규화·집계·조인<br/>+ 정책 분야 분류]
  end

  subgraph DB["SQLite (Django ORM)"]
    D1[(Bill 8,023)]
    D2[(Member 942 · PartyVoteStat 37)]
    D3[(BillPartyVote 92,573)]
    D4[(BillSimilarity 65,307)]
  end

  subgraph Analytics["scripts/build_analytics.py"]
    S1[한국어 토크나이저]
    S2[TF-IDF 4,000 어휘]
    S3[K-Means k=8/12/16 + JSD MDS]
    S4[Cosine top-10 이웃]
    S5[키워드 연도·월별 트렌드]
    S6[보고서 Markdown]
  end

  subgraph Web["Django 웹 (radar)"]
    W1["/ 대시보드"]
    W2["/network/ 다크 그래프"]
    W3["/topics/ 토픽 거리맵"]
    W4["/trends/ · /report/"]
    W5["/bills/ · /bills/<id>/"]
    W6["/api/* JSON·CSV"]
  end

  A1 & A2 & A3 & A4 & A5 & A6 --> E1 --> D1 & D2 & D3
  D1 --> S1 --> S2 --> S3 --> D1
  S2 --> S4 --> D4
  S2 --> S5 --> W4
  S3 --> S6 --> W4
  D1 & D2 & D3 & D4 --> W1 & W2 & W3 & W4 & W5 & W6
```

**파이프라인 단계**

1. `scripts/ingest_laws_radar.py` — CSV → `Bill`(8,023) · `Member`(942) · `PartyVoteStat`(37) · `BillPartyVote`(92,573) 적재, 표결일·찬반 집계, 정책 분야 분류, `data/etl_report.json` 작성 (~45초)
2. `scripts/build_analytics.py` — TF-IDF → K-Means(k=8/12/16) → JSD MDS 좌표 → 후보 용어(p_w, p_w|t) → 코사인 top-10 이웃(65,307) → `data/analytics/topic_models.json` · `trends.json` · `summary.json` · `reports/policy_trend_report.md` (~30초)
3. `python manage.py runserver` — 웹 UI/API 제공

**기술 스택**: Python 3.12 · Django 5.1+ · SQLite · pandas · scikit-learn · SciPy · D3 v7(로컬 번들, CDN 무관) · Canvas 2D · GitHub Actions

---

## 6. 로컬 원클릭 실행

### 요구사항
- Python 3.10+ (개발·검증 환경 3.12), git, (스크린샷 재촬영 시) Playwright Chromium

### 한 번에 실행

```bash
git clone https://github.com/kgs3770/policy-radar.git
cd policy-radar
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

bash scripts/run_all.sh          # laws-radar 자동 클론 → migrate → ETL → 분석 산출물 생성
python manage.py runserver 127.0.0.1:8000
# → http://127.0.0.1:8000/
```

- `scripts/run_all.sh`는 `../laws-radar-ref`가 없으면 `git clone --depth 1 https://github.com/kgs3770/laws-radar.git ../laws-radar-ref`를 자동 수행합니다.
- 이미 받아둔 laws-radar 체크아웃이 있으면 `LAWS_RADAR_DIR=/path/to/laws-radar bash scripts/run_all.sh`로 지정하세요.
- 산출물: `data/policyradar.sqlite3`(gitignored), `data/analytics/*.json`, `reports/policy_trend_report.md`

### 단계별 실행

```bash
python manage.py migrate --noinput
python scripts/ingest_laws_radar.py --source ../laws-radar-ref
python scripts/build_analytics.py
python manage.py runserver
```

### 스크린샷 재촬영 (선택)

```bash
python manage.py runserver 127.0.0.1:8765 --noreload &
python scripts/capture_screenshots.py --base-url http://127.0.0.1:8765
# docs/screenshots/01_dashboard.png … 07_report.png (1440×900 viewport, 2x DPR = 2880×1800)
```

### 국회 OpenAPI 최신 데이터 수집 (선택, API 키 필요)

```bash
export ASSEMBLY_API_KEY='...'
python collectors/assembly_api.py passed-ids --age 22 --out data/updates/passed_bill_ids_22.csv
python collectors/assembly_api.py votes --age 22 \
    --ids-csv data/updates/passed_bill_ids_22.csv --out data/updates/vote_results_22.csv
# 또는 한 번에: python collectors/assembly_api.py collect --age 22 --out-dir data/updates
```

---

## 7. API 엔드포인트

| Method | Endpoint | 설명 |
| --- | --- | --- |
| GET | `/api/dashboard/?age=22&k=12` | KPI, 대수별·연도별·분야별·정당별 집계, TOP 법안/키워드 |
| GET | `/api/bills/?q=&field=&age=&year=&topic=&sort=&page=&per_page=` | 법안 검색·필터·페이지네이션 (기본 `analyzed=1`, 전체는 `analyzed=0`) |
| GET | `/api/bills/export/?format=csv\|json` | 현재 필터 조건 그대로 내보내기 |
| GET | `/api/bills/<bill_id>/` | 법안 상세 + 유사 법안·동일 토픽/분야·정당별 표결·연도 분포·토픽 정보 |
| GET | `/api/network/?field=&topic=&q=&limit=` | 네트워크 노드(≤1,500)/엣지(score ≥ 0.12) |
| GET | `/api/topics/?k=8\|12\|16` | 사전 계산된 토픽 모델(좌표·비중·후보 용어) |
| GET | `/api/topics/<k>/<topic_id>/bills/` | 해당 토픽 클러스터의 법안 목록 |
| GET | `/api/trends/` | 140개 키워드 연도·월별 추이, 급상승·신규·분야 트렌드 |
| GET | `/api/trends/keyword/?kw=주택` | 키워드 통계 + 언급 법안 목록 |
| GET | `/report/` · `/report/download/` | 자동 생성 Markdown 보고서 웹 뷰 / 다운로드 |

---

## 8. 테스트 · CI

```bash
python manage.py check
python -m pytest tests -q          # 파이프라인 단위 테스트 12 + 실DB 무결성 3(DB 없으면 skip)
python manage.py test radar        # 뷰·API·모델 테스트 14
python manage.py makemigrations --check --dry-run
```

- **실DB 무결성 테스트** (`tests/test_pipeline.py`): 8,023 / 6,542 / 7,237 / 2,155,210 / 1,491,211 / 15,576, `BillSimilarity` 65,307, 토픽 모델 share 합=1, 산출물 JSON·보고서 존재 등
- **Django 테스트** (`radar/tests.py`): 5개 페이지 200, 대시보드 API 스키마·대수 필터, 법안 검색·필터·페이지네이션, CSV/JSON 내보내기, 법안 상세 관계 데이터, 네트워크 노드/엣지, 토픽·트렌드 API, 404, 모델 속성
- **CI** (`.github/workflows/ci.yml`): push/PR 시 Python 3.12 + 의존성 설치 → `manage.py check` → `pytest` → `manage.py test radar` → 마이그레이션 drift 검사

---

## 9. 프로젝트 구조

```text
policy-radar/
├─ manage.py
├─ policyradar/                 # Django 설정 · URL 라우팅 · WSGI/ASGI
├─ radar/                       # 메인 앱
│  ├─ models.py                 # Bill · Member · PartyVoteStat · BillPartyVote · BillSimilarity
│  ├─ fields.py                 # 16개 정책 분야 키워드 사전(자체 분류)
│  ├─ nlp.py                    # 한국어 경량 토크나이저 (+ KoNLPy 옵션)
│  ├─ analytics.py              # TF-IDF · K-Means · JSD-MDS · relevance · Cosine · Trends
│  ├─ stats.py                  # 대시보드 집계 쿼리
│  ├─ reporting.py              # Markdown 보고서 생성
│  ├─ md.py                     # 경량 Markdown→HTML 렌더러
│  ├─ views.py / api.py         # 페이지 8개 · API 12개
│  ├─ templates/radar/          # base · dashboard · network · topics · trends · report · bills · bill_detail
│  ├─ static/radar/             # style.css · js 5종 · vendor/d3.v7.min.js (로컬 번들)
│  └─ tests.py                  # Django 테스트 14
├─ collectors/assembly_api.py   # 국회 의안정보 OpenAPI 수집기 (laws-radar 수집 코드 정리·확장)
├─ scripts/
│  ├─ ingest_laws_radar.py      # ETL (CSV → SQLite)
│  ├─ build_analytics.py        # 분석 산출물 + 보고서 생성
│  ├─ capture_screenshots.py    # Playwright 스크린샷 촬영
│  └─ run_all.sh                # 원클릭 부트스트랩
├─ data/
│  ├─ analytics/                # topic_models.json · trends.json · summary.json (커밋)
│  ├─ etl_report.json           # 적재 건수·한계 기록 (커밋)
│  └─ policyradar.sqlite3       # 생성물 (gitignored)
├─ reports/policy_trend_report.md
├─ docs/screenshots/            # 01~07 최종 스크린샷 (2880×1800)
├─ tests/test_pipeline.py       # pytest 파이프라인 + 실DB 무결성
└─ .github/workflows/ci.yml
```

---

## 10. 데이터 한계 및 윤리적 표기

이 프로젝트는 **없는 숫자를 만들지 않습니다.** 모든 화면·보고서·README에 아래 한계를 명시합니다.

1. **가결 법률안만 존재**: 원본은 원안·수정가결 의안만 수록합니다. 전체 발의 목록이 없어 "발의 대비 가결률(반영률)"은 제공하지 않으며, 대신 "표결 찬성률·찬성 비중"을 사용합니다.
2. **위원회 컬럼 부재**: 법안별 소관위원회 데이터가 원본에 없어, **키워드 사전 기반 16개 정책 분야(자체 분류)**로 대체했습니다. UI에서 항상 "자체 분류"로 표기합니다.
3. **텍스트 결측**: 8,023건 중 6,542건(81.5%)만 Gemini 키워드/요약이 있으며, 나머지 1,481건은 법안 목록 기본 필터에서 제외(필요 시 `전체 가결 법안 포함` 선택).
4. **22대 수집 범위**: 2024-05~**2025-05-01** 표결분만 포함(전체 임기 아님). 대수 간 단순 비교 시 이 점을 함께 표기합니다.
5. **제외 데이터**: `preprocessing/bill_summary/PDF_summary/*.csv`는 의안번호가 `BILL_NO`와 578건 중 1건만 일치해 잘못된 조인을 피하기 위해 사용하지 않았습니다(`etl_report.json`에 기록).
6. **토픽 모델 성격**: LDA가 아닌 **TF-IDF + K-Means** 클러스터링이며, 거리맵은 Jensen–Shannon 발산 MDS입니다. relevance 공식·레이아웃은 pyLDAvis(Sievert & Shirley 2014)를 따릅니다.
7. **개인정보 없음**: 국회 공개 의안·표결 데이터만 사용하며, 개발자 개인 정보·본명·기타 활동 정보는 포함하지 않았습니다.

---

## 11. 직무 연계 포인트

| 기관·직무 | 연계 포인트 |
| --- | --- |
| **서울연구원** (정책연구·데이터 분석) | 8,023건 가결 법률안×2,155,210건 표결 기록을 **정책 분야·키워드·정당 성향**으로 재구성한 정책 모니터링 파이프라인. TF-IDF/K-Means/MDS 기반 **토픽 도출 및 보고서 자동화**(`policy_trend_report.md`)는 정책 아젠다 발굴·근거 생성 업무에 직접 대응 |
| **서울AI재단** (AI·데이터·디지털 전환) | API 키 없이 재현되는 **한국어 NLP 파이프라인**(토크나이저→TF-IDF→클러스터링→시각화), 65,307쌍 코사인 그래프, 인터랙티브 Canvas/SVG 시각화, **Django REST형 API·CI/테스트**로 데이터 서비스 전 과정 구현 역량 시연 |
| **서울경제진흥원** (산업·창업 정책 데이터) | "경제·산업·중소기업", "금융·보험·투자", "과학기술·정보통신" 분야의 **정책 키워드 급상승·신규 이슈**(전세사기, 국가유산 등) 추적과 분야별 추이·정당별 표결 성향을 통해 **산업 정책 변화 모니터링·정책 수요 분석** 대시보드로 확장 가능 |

---

## 출처 및 라이선스

- 원본 데이터 수집: [`kgs3770/laws-radar`](https://github.com/kgs3770/laws-radar) — 국회 의안정보시스템 OpenAPI(의안 접수 목록 `BILLRCP`, 본회의 표결 결과 `nojepdqqaweusdfbi`) 기반
- 본 저장소의 코드·분석·시각화·보고서는 PolicyRadar 프로젝트 결과물입니다.
