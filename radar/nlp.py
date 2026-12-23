"""Lightweight Korean tokenizer for PolicyRadar.

Runs with the standard library only (no Java / KoNLPy required).  If KoNLPy
(`konlpy.tag.Okt`) is installed, pass ``use_okt=True`` to use its nouns; the
output type is identical (list of tokens) so the TF-IDF pipeline is unchanged.
"""
from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9]*")

# Korean particles / endings stripped from token tails (longest first).
_PARTICLES = sorted(
    [
        "에서는", "으로서는", "으로써", "으로서", "에서도", "에서의", "으로는",
        "까지는", "까지도", "부터는", "에서", "으로", "에게", "한테", "까지", "부터",
        "보다", "처럼", "이나", "라도", "와는", "과는", "로서", "로써", "의", "은",
        "는", "이", "가", "을", "를", "에", "로", "도", "만", "과", "와", "나",
    ],
    key=len,
    reverse=True,
)

# Generic legislative vocabulary that carries little topical signal.
STOPWORDS = {
    "규정", "지원", "근거", "마련", "법률", "운영", "관리", "필요", "지정", "제도",
    "강화", "설치", "사업", "국가", "국민", "수립", "개선", "현행법", "확대",
    "변경", "추가", "제고", "관련", "제공", "시행", "개정", "대상", "사용", "이하",
    "발생", "포함", "이상", "법적", "적용", "정보", "제출", "범위", "명시", "요청",
    "보완", "추진", "절차", "방지", "활용", "연장", "목적", "어려움", "신청", "등",
    "및", "또는", "그리고", "그러나", "하지만", "또한", "위해", "통해", "의해",
    "대한", "관한", "위한", "통한", "따른", "의한", "모든", "그", "이", "저",
    "것", "수", "경우", "때", "있다", "없다", "한다", "된다", "이다", "아니다",
    "대하여", "있어", "따라", "이를", "법", "법안", "법률안", "일부개정법률안",
    "전부개정법률안", "개정법률안", "대안", "재의", "의안", "내용", "경우에는",
    "사항", "기준", "활동", "역할", "결과", "시행령", "시행규칙", "부칙", "조문",
    "권고", "점검", "평가", "보호", "제한", "금지", "의무", "허가", "신고",
    "등록", "인증", "심사", "조사", "지급", "부과", "징수", "감면", "확인",
    "결정", "운영한다", "한다", "한다.", "경우", "때문", "위하여", "통하여",
    "대하여", "한편", "또한", "다만", "이에", "이로", "그리하여", "있도록",
    "하는", "되는", "있으며", "하며", "하고", "하거나", "있는", "없는",
    # Summary-sentence endings / generic legislative words (added after v1 review)
    "신설함", "신설", "개선함", "증대", "증가", "감소", "확보", "인해",
    "해소하기", "해소", "해결하기", "해결", "미비", "미흡", "미비점", "부재",
    "필요성", "부족", "마련함", "마련", "대통령령", "예방", "이용", "조성",
    "여부", "등에", "도입", "문제", "지적", "삭제", "폐지", "완화", "축소",
    "규정함", "명시함", "신설한다", "개정한다", "현실화", "합리화", "구체화",
    "명확화", "정비", "촉진", "활성화", "기반", "위원회", "위원", "업무",
    "사항", "사안", "필요함", "그리고", "또는", "따라", "따른", "따르면",
    "의하면", "의해", "대해", "대비", "관하여", "관해", "위해서", "위해서는",
    "그밖에", "그밖에", "함께", "각각", "여러", "일부", "전체", "해당",
    "이러한", "그러한", "이런", "저런", "어떤", "무엇", "등등", "기준",
    "내용", "경우", "경우에는", "되는", "하는", "있다", "없다", "아니다",
    "대통령", "장관", "정부", "지방자치단체", "특별시", "광역시",
}

try:  # optional KoNLPy support
    from konlpy.tag import Okt as _Okt  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    _Okt = None


def _strip_particle(token: str) -> str:
    for p in _PARTICLES:
        if token.endswith(p) and len(token) - len(p) >= 2:
            return token[: -len(p)]
    return token


def normalize(token: str) -> str:
    token = token.strip("·.,()[]{}'\"“”‘’")
    if len(token) >= 2 and token.endswith("법") and len(token) > 3:
        return token
    # verb-ish endings produced by summary sentences: '해소하기', '신설함' ...
    for suf in ("하기", "함", "됨"):
        if token.endswith(suf) and len(token) - len(suf) >= 2:
            token = token[: -len(suf)]
            break
    return _strip_particle(token)


def fallback_nouns(text: str) -> list[str]:
    """Regex noun-ish tokenizer used when KoNLPy is not available."""
    out: list[str] = []
    for raw in _TOKEN_RE.findall(text or ""):
        if raw.isdigit():
            continue
        tok = normalize(raw)
        if len(tok) < 2 or tok.isdigit():
            continue
        if tok in STOPWORDS:
            continue
        out.append(tok)
    return out


def tokenize(text: str, use_okt: bool = False) -> list[str]:
    """Tokenize Korean bill text into keywords.

    Uses KoNLPy Okt nouns when requested *and* installed, otherwise the
    dependency-free regex/suffix stripper.
    """
    if use_okt and _Okt is not None:
        okt = _Okt()
        nouns = [t for t in okt.nouns(text or "") if len(t) >= 2 and t not in STOPWORDS]
        return nouns
    return fallback_nouns(text)


def topic_label_terms(topic_label: str) -> list[str]:
    """'법인세, 과세이연, 세액공제, 내국법인' -> ['법인세', ...]"""
    return [t.strip() for t in (topic_label or "").split(",") if t.strip()]


def build_document(title: str, topic_label: str, key_text: str, summary_short: str = "") -> str:
    """Assemble the tokenizable document for one bill.

    Only title + Gemini topic label + Gemini keyword text are used.  The
    generated summary sentence is intentionally excluded: it adds boilerplate
    verbs ('신설함', '개선함', '해소하기') that blurred the K-Means clusters in
    the first pipeline review.  `summary_short` is kept in the signature for
    backwards compatibility.
    """
    title_part = (title or "").replace("일부개정법률안", " ").replace("전부개정법률안", " ")
    title_part = title_part.replace("법률안", " ").replace("(대안)", " ").replace("(재의)", " ")
    tl = (topic_label or "").replace(",", " ")
    return " ".join(
        [
            title_part,
            title_part,
            tl,
            tl,
            key_text or "",
        ]
    )
