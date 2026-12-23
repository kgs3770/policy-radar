"""PolicyRadar analytics: Korean text preprocessing, TF-IDF, K-Means topic
modelling, MDS intertopic distance map, cosine similarity and keyword trends.

All functions accept plain Python lists / numpy arrays so they can be unit
tested on tiny synthetic corpora without touching the database.

Reference output layout follows pyLDAvis (Sievert & Shirley, 2014):
  * intertopic distance map via multidimensional scaling of Jensen-Shannon
    divergence between topic-term distributions
  * "Top-30 Most Relevant Terms" ranked by
    relevance(w | t) = λ · log p(w|t) + (1-λ) · log(p(w|t) / p(w))
  * overall term frequency vs. estimated frequency within the selected topic

The original laws-radar project used LDA with Gemini keyword texts; PolicyRadar
replaces the topic engine with TF-IDF + Cosine + K-Means (optionally with
hierarchical clustering) while keeping the same visual grammar.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np
from scipy.spatial.distance import squareform
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.manifold import MDS
from sklearn.metrics.pairwise import cosine_similarity

from .nlp import STOPWORDS, tokenize

DEFAULT_K = 12
SUPPORTED_KS = [8, 12, 16]
MAX_FEATURES = 4000
MIN_DF = 3
MAX_DF = 0.35


# ---------------------------------------------------------------------------
# Vectorisation
# ---------------------------------------------------------------------------
def build_documents(rows: Iterable[dict]) -> list[str]:
    """rows: dicts with title, topic_label, key_text, summary_short."""
    from .nlp import build_document

    return [
        build_document(
            r.get("title") or "",
            r.get("topic_label") or "",
            r.get("key_text") or "",
            r.get("summary_short") or "",
        )
        for r in rows
    ]


def fit_tfidf(docs: Sequence[str], max_features: int = MAX_FEATURES, min_df: int = MIN_DF, max_df: float = MAX_DF):
    """Return (vectorizer, X_csr) with L2-normalised TF-IDF rows."""
    vec = TfidfVectorizer(
        tokenizer=lambda t: tokenize(t),
        token_pattern=None,
        lowercase=False,
        min_df=min_df,
        max_df=max_df,
        max_features=max_features,
        sublinear_tf=True,
        ngram_range=(1, 1),
    )
    X = vec.fit_transform(docs)
    return vec, X


def count_matrix(docs: Sequence[str], vocabulary: dict) -> np.ndarray:
    cv = CountVectorizer(
        tokenizer=lambda t: tokenize(t),
        token_pattern=None,
        lowercase=False,
        vocabulary=vocabulary,
    )
    return cv.transform(docs).toarray()


# ---------------------------------------------------------------------------
# Topic modelling
# ---------------------------------------------------------------------------
def cluster_topics(X, k: int = DEFAULT_K, method: str = "kmeans", random_state: int = 42):
    """Cluster the TF-IDF matrix.  method: 'kmeans' | 'hierarchical'."""
    n = X.shape[0]
    k = max(2, min(k, n))
    if method == "hierarchical":
        dense = X.toarray() if hasattr(X, "toarray") else np.asarray(X)
        model = AgglomerativeClustering(n_clusters=k, metric="cosine", linkage="average")
        labels = model.fit_predict(dense)
        centers = np.vstack([dense[labels == i].mean(axis=0) for i in range(k)])
    else:
        model = KMeans(n_clusters=k, n_init=10, random_state=random_state)
        labels = model.fit_predict(X)
        centers = model.cluster_centers_
    return labels, centers


def _js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    m = 0.5 * (p + q)
    eps = 1e-12

    def kl(a, b):
        mask = a > eps
        return float(np.sum(a[mask] * np.log(a[mask] / np.maximum(b[mask], eps))))

    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def intertopic_mds(topic_term: np.ndarray) -> np.ndarray:
    """2D coordinates of topics from JSD distances (pyLDAvis style)."""
    k = topic_term.shape[0]
    if k < 3:
        return np.zeros((k, 2))
    dist = np.zeros((k, k))
    for i in range(k):
        for j in range(i + 1, k):
            d = _js_divergence(topic_term[i], topic_term[j])
            dist[i, j] = dist[j, i] = d
    dist = np.maximum(dist, 0)
    try:
        # scikit-learn >= 1.10: metric='precomputed' takes the distance matrix
        mds = MDS(
            n_components=2,
            metric="precomputed",
            metric_mds=True,
            n_init=4,
            random_state=42,
            normalized_stress="auto",
        )
        coords = mds.fit_transform(dist)
    except TypeError:  # scikit-learn < 1.10 API
        coords = MDS(
            n_components=2,
            dissimilarity="precomputed",
            random_state=42,
            normalized_stress="auto",
        ).fit_transform(dist)
    # standardise onto a readable [-1, 1] plane (pyLDAvis scales PC1/PC2)
    max_abs = np.abs(coords).max() or 1.0
    return coords / max_abs


def topic_model_from_matrix(
    X,
    docs: Sequence[str],
    k: int = DEFAULT_K,
    bill_ids: Sequence[str] | None = None,
    titles: Sequence[str] | None = None,
    method: str = "kmeans",
    top_terms_per_topic: int = 12,
    candidate_terms: int = 60,
) -> dict:
    """Build the JSON-serialisable topic model used by /topics/ and /api/topics/."""
    labels, centers = cluster_topics(X, k=k, method=method)
    k = int(max(labels) + 1)
    # vocabulary is attached by the caller via set_vocabulary(vectorizer)
    C = count_matrix(docs, _VOCAB_CACHE["vocab_map"])
    vocab = _VOCAB_CACHE["vocab"]

    topic_term = np.zeros((k, len(vocab)), dtype=float)
    topic_counts = np.zeros((k, len(vocab)), dtype=float)
    sizes = np.zeros(k, dtype=int)
    centroid_terms = []
    for t in range(k):
        mask = labels == t
        sizes[t] = int(mask.sum())
        topic_counts[t] = C[mask].sum(axis=0)
        topic_term[t] = (topic_counts[t] + 0.5) / (topic_counts[t].sum() + 0.5 * len(vocab))
        order = np.argsort(-centers[t])[:top_terms_per_topic]
        centroid_terms.append([vocab[i] for i in order])

    overall_counts = C.sum(axis=0)
    total_tokens = max(float(overall_counts.sum()), 1.0)
    p_w = (overall_counts + 0.5) / (total_tokens + 0.5 * len(vocab))
    coords = intertopic_mds(topic_term)

    topics = []
    for t in range(k):
        # candidate terms: union of top by in-topic count and top by centroid weight
        by_count = np.argsort(-topic_counts[t])[:candidate_terms]
        by_center = np.argsort(-centers[t])[:candidate_terms]
        cand = []
        seen = set()
        for idx in list(by_count) + list(by_center):
            idx = int(idx)
            if idx in seen:
                continue
            seen.add(idx)
            cand.append(
                {
                    "term": vocab[idx],
                    "overall": int(overall_counts[idx]),
                    "topic_count": int(topic_counts[t, idx]),
                    "p_w": float(p_w[idx]),
                    "p_w_t": float(max(topic_counts[t, idx], 0.5) / max(topic_counts[t].sum(), 1.0)),
                }
            )
        if bill_ids is not None:
            mask = labels == t
            # top bills by TF-IDF mass on the topic centroid
            sims = X[mask] @ centers[t]
            idxs = np.argsort(-sims)[:8]
            member_idx = np.where(mask)[0][idxs]
            sub_ids = [bill_ids[i] for i in member_idx]
            sub_titles = [titles[i] for i in member_idx] if titles is not None else [""] * len(sub_ids)
            top_bills = [{"bill_id": b, "title": ti} for b, ti in zip(sub_ids, sub_titles)]
            cluster_bill_ids = [bill_ids[i] for i in np.where(mask)[0]]
        else:
            top_bills = []
            cluster_bill_ids = []
        topics.append(
            {
                "id": t + 1,
                "size": int(sizes[t]),
                "share": round(float(sizes[t]) / max(len(labels), 1), 4),
                "x": round(float(coords[t, 0]), 4),
                "y": round(float(coords[t, 1]), 4),
                "label": " · ".join(centroid_terms[t][:3]),
                "centroid_terms": centroid_terms[t],
                "candidates": cand,
                "top_bills": top_bills,
                "bill_ids": cluster_bill_ids,
            }
        )

    model = {
        "k": k,
        "method": method,
        "n_docs": int(X.shape[0]),
        "n_terms": int(len(vocab)),
        "n_tokens": int(total_tokens),
        "topics": topics,
        "formula_note": "relevance(w | t) = λ · log p(w|t) + (1 - λ) · log(p(w|t) / p(w))  (Sievert & Shirley 2014)",
    }
    return {"model": model, "labels": labels.tolist()}


# The TF-IDF vectorizer owns the vocabulary; the module keeps a small cache so
# topic_model_from_matrix can count terms with exactly the same vocabulary.
_VOCAB_CACHE: dict = {}


def set_vocabulary(vectorizer: TfidfVectorizer) -> None:
    vocab_map = vectorizer.vocabulary_
    vocab = [None] * len(vocab_map)
    for term, idx in vocab_map.items():
        vocab[idx] = term
    _VOCAB_CACHE["vocab_map"] = vocab_map
    _VOCAB_CACHE["vocab"] = vocab


# ---------------------------------------------------------------------------
# Similarity
# ---------------------------------------------------------------------------
def top_similar_pairs(X, bill_ids: Sequence[str], top_n: int = 10, min_score: float = 0.12, chunk: int = 512):
    """Cosine similarity top-N per bill (excluding self).  Returns list of
    (bill_id, similar_id, score)."""
    pairs: list[tuple[str, str, float]] = []
    n = X.shape[0]
    Xt = X.T.tocsc()
    for start in range(0, n, chunk):
        block = X[start : start + chunk]
        sims = (block @ Xt).toarray()
        for i in range(sims.shape[0]):
            row = sims[i]
            row[i + start] = -1.0
            order = np.argpartition(-row, min(top_n, n - 1))[: top_n + 1]
            order = order[np.argsort(-row[order])]
            count = 0
            for j in order:
                if j == i + start:
                    continue
                score = float(row[j])
                if score < min_score:
                    break
                pairs.append((bill_ids[i + start], bill_ids[j], round(score, 4)))
                count += 1
                if count >= top_n:
                    break
    return pairs


# ---------------------------------------------------------------------------
# Keyword trends
# ---------------------------------------------------------------------------
def build_trends(
    docs: Sequence[str],
    metas: Sequence[dict],
    vocabulary: dict,
    years: Sequence[int] | None = None,
    top_terms: int = 140,
    monthly_terms: int = 36,
) -> dict:
    """Keyword counts by year / month, rising & new-entrant keywords, field trends.

    metas: aligned list of dicts with keys: bill_id, title, field, vote_year,
    vote_month, age.  Bills without a roll-call date are excluded from the
    time series (counted separately as `undated`).
    """
    C = count_matrix(docs, vocabulary)
    vocab = [None] * len(vocabulary)
    for term, idx in vocabulary.items():
        vocab[idx] = term

    years = sorted(years or {m.get("vote_year") for m in metas if m.get("vote_year")})
    years = [int(y) for y in years if y]
    year_idx = {y: i for i, y in enumerate(years)}
    month_list = sorted({m.get("vote_month") for m in metas if m.get("vote_month")})
    month_idx = {mo: i for i, mo in enumerate(month_list)}

    N = C.shape[0]
    doc_has = (C > 0).astype(int)
    overall = doc_has.sum(axis=0)
    order = np.argsort(-overall)[:top_terms]

    # year x term doc-frequency matrix
    Y = np.zeros((len(years), C.shape[1]), dtype=int)
    M = np.zeros((len(month_list), C.shape[1]), dtype=int)
    for i, m in enumerate(metas):
        y = m.get("vote_year")
        if y in year_idx:
            Y[year_idx[y]] += doc_has[i]
        mo = m.get("vote_month")
        if mo in month_idx:
            M[month_idx[mo]] += doc_has[i]

    term_fields: dict[int, dict] = {}
    field_names = sorted({m.get("field") or "기타·공통" for m in metas})
    F = np.zeros((len(years), len(field_names)), dtype=int)
    f_idx = {f: i for i, f in enumerate(field_names)}
    age_list = sorted({m.get("age") for m in metas if m.get("age")})
    age_idx = {a: i for i, a in enumerate(age_list)}
    A = np.zeros((len(age_list), C.shape[1]), dtype=int)
    for i, m in enumerate(metas):
        if m.get("age") in age_idx:
            A[age_idx[m["age"]]] += doc_has[i]
        y = m.get("vote_year")
        if y in year_idx:
            F[year_idx[y], f_idx[m.get("field") or "기타·공통"]] += 1
    for idx in order:
        # which fields use this term most (document frequency per field)
        fcount = {}
        for i, m in enumerate(metas):
            if C[i, idx] > 0:
                f = m.get("field") or "기타·공통"
                fcount[f] = fcount.get(f, 0) + 1
        term_fields[int(idx)] = dict(sorted(fcount.items(), key=lambda kv: -kv[1])[:4])

    total_c = C.sum(axis=0)
    keywords = []
    for idx in order:
        idx = int(idx)
        term = vocab[idx]
        yearly = [int(Y[y_i, idx]) for y_i in range(len(years))]
        monthly = [int(M[m_i, idx]) for m_i in range(len(month_list))]
        keywords.append(
            {
                "term": term,
                "docs": int(overall[idx]),
                "total_count": int(total_c[idx]),
                "yearly": yearly,
                "monthly": monthly,
                "by_age": {str(a): int(A[age_idx[a], idx]) for a in age_list},
                "fields": term_fields.get(idx, {}),
            }
        )

    # ---- rising keywords: 2023 -> 2024, normalised by billed volume -----
    def _year_count(term_idx: int, y: int) -> int:
        if y not in year_idx:
            return 0
        return int(Y[year_idx[y], term_idx])

    year_totals = {y: max(int(Y[year_idx[y]].sum()), 1) for y in years}

    def _rate(term_idx: int, y: int) -> float:
        """mentions per 1,000 dated bills in year y"""
        return _year_count(term_idx, y) / year_totals.get(y, 1) * 1000.0

    n_terms = len(vocab)
    first_year = {}
    for idx in range(n_terms):
        ys = [y for y in years if Y[year_idx[y], idx] > 0]
        first_year[idx] = ys[0] if ys else None

    rising = []
    for idx in range(n_terms):
        c24 = _year_count(idx, 2024)
        c23 = _year_count(idx, 2023)
        if c24 < 4:
            continue
        r24, r23 = _rate(idx, 2024), _rate(idx, 2023)
        growth = (r24 - r23) / (r23 + 0.5)
        if growth > 0.05:
            rising.append(
                {
                    "term": vocab[idx],
                    "c2023": c23,
                    "c2024": c24,
                    "rate2023": round(r23, 1),
                    "rate2024": round(r24, 1),
                    "growth": round(growth, 2),
                    "total": int(overall[idx]),
                    "fields": term_fields.get(idx, {}),
                }
            )
    rising.sort(key=lambda r: (-r["growth"], -r["c2024"]))
    rising = rising[:12]

    new_entrants = []
    for idx in range(n_terms):
        fy = first_year.get(idx)
        if fy is not None and fy >= 2022 and int(overall[idx]) >= 6:
            new_entrants.append(
                {
                    "term": vocab[idx],
                    "first_year": int(fy),
                    "total": int(overall[idx]),
                    "yearly": [int(Y[y_i, idx]) for y_i in range(len(years))],
                    "fields": term_fields.get(idx, {}),
                }
            )
    new_entrants.sort(key=lambda r: (-r["total"], -r["first_year"]))
    new_entrants = new_entrants[:12]

    # ---- field trends (share of that year's analysed bills) -------------
    field_trend = []
    year_field_totals = {y: max(int(F[year_idx[y]].sum()), 1) for y in years}
    for f in field_names:
        fi = f_idx[f]
        counts = [int(F[y_i, fi]) for y_i in range(len(years))]
        shares = [round(counts[i] / year_field_totals[years[i]] * 100, 2) for i in range(len(years))]
        s24 = shares[-1] if len(shares) >= 1 else 0
        s23 = shares[-2] if len(shares) >= 2 else 0
        growth = (s24 - s23) / (s23 + 0.5)
        if len(shares) >= 2:
            x = np.arange(len(shares))
            slope = float(np.polyfit(x, shares, 1)[0])
        else:
            slope = 0.0
        field_trend.append(
            {
                "field": f,
                "yearly": counts,
                "shares": shares,
                "total": int(sum(counts)),
                "growth": round(growth, 2),
                "slope": round(slope, 3),
            }
        )
    field_trend.sort(key=lambda r: (-r["growth"], -r["total"]))

    dated = sum(1 for m in metas if m.get("vote_year"))
    return {
        "years": years,
        "months": month_list,
        "n_bills": N,
        "n_dated": dated,
        "n_undated": N - dated,
        "keywords": keywords,
        "rising": rising,
        "new_entrants": new_entrants,
        "field_trend": field_trend,
    }


def relevance(lam: float, p_w_t: float, p_w: float) -> float:
    """pyLDAvis relevance.  Returns -inf-safe value."""
    p_w_t = max(p_w_t, 1e-12)
    p_w = max(p_w, 1e-12)
    return lam * math.log(p_w_t) + (1 - lam) * math.log(p_w_t / p_w)


def top_relevant_terms(candidates: Sequence[dict], lam: float = 0.6, top_n: int = 30) -> list[dict]:
    ranked = sorted(candidates, key=lambda c: -relevance(lam, c["p_w_t"], c["p_w"]))[:top_n]
    return ranked


def hierarchical_clusters(X, k: int = DEFAULT_K):
    """Optional hierarchical (cosine, average linkage) clustering."""
    labels, _ = cluster_topics(X, k=k, method="hierarchical")
    return labels
