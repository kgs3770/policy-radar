"""Data model for PolicyRadar.

Every number surfaced in the UI comes from the real National Assembly dataset
of `kgs3770/laws-radar` that is loaded into these tables by
`scripts/ingest_laws_radar.py`.

Dataset caveats (mirrored in the UI):
* The reused dataset stores *passed* bills (원안/수정가결) only.  There is no
  table of all introduced bills, so "발의 대비 가결률" cannot be computed and is
  never shown.
* A committee column for each bill does not exist in the source files.  Policy
  fields (`Bill.field`) are a transparent keyword-dictionary classification
  built by `radar/fields.py` and labelled as such in the UI.
* 6,542 of the 8,023 passed bills have Gemini keyword text / summaries; the
  remaining 1,481 only carry id, age and roll-call results.
"""
from django.db import models


class Bill(models.Model):
    bill_id = models.CharField(primary_key=True, max_length=64)
    bill_no = models.IntegerField(null=True, blank=True, db_index=True)
    age = models.SmallIntegerField(db_index=True, help_text="20 / 21 / 22대")
    title = models.CharField(max_length=300, blank=True, db_index=True)
    passed = models.BooleanField(default=True)
    analyzed = models.BooleanField(default=False, db_index=True)

    # Derived policy field (keyword dictionary, see radar/fields.py)
    field = models.CharField(max_length=40, blank=True, db_index=True)

    # Source clusters from laws-radar (Gemini topic_label / k-means cluster)
    topic_gemini = models.IntegerField(null=True, blank=True)
    topic_label = models.CharField(max_length=300, blank=True)
    cluster = models.IntegerField(null=True, blank=True)
    cluster_keywords = models.CharField(max_length=300, blank=True)

    # Text fields
    key_text = models.TextField(blank=True, help_text="Gemini 추출 키워드 텍스트")
    cleaned = models.TextField(blank=True)
    summary_short = models.TextField(blank=True, help_text="한 줄 요약")
    summary_long = models.TextField(blank=True, help_text="의안 요약문")
    full_text = models.TextField(blank=True, help_text="제안이유 원문")
    url = models.CharField(max_length=400, blank=True)

    # Roll-call result (vote_results_*.csv aggregated per BILL_ID)
    vote_date = models.DateField(null=True, blank=True, db_index=True)
    vote_year = models.SmallIntegerField(null=True, blank=True, db_index=True)
    vote_month = models.CharField(max_length=7, blank=True, db_index=True)  # YYYY-MM
    vote_total = models.IntegerField(default=0)
    vote_yes = models.IntegerField(default=0)
    vote_no = models.IntegerField(default=0)
    vote_abstain = models.IntegerField(default=0)
    vote_absent = models.IntegerField(default=0)

    # PolicyRadar TF-IDF + K-Means topic (radar/analytics.py)
    tfidf_topic = models.IntegerField(null=True, blank=True, db_index=True)
    sim_strength = models.FloatField(default=0.0, db_index=True, help_text="상위 코사인 유사도 합(네트워크 중심도)")

    class Meta:
        ordering = ["-vote_date", "bill_no"]
        indexes = [
            models.Index(fields=["age", "field"]),
            models.Index(fields=["tfidf_topic"]),
        ]

    def __str__(self):
        return f"[{self.age}대] {self.title or self.bill_id}"

    @property
    def yes_rate(self):
        """찬성 / (찬성 + 반대).  None when there was no roll-call vote."""
        base = self.vote_yes + self.vote_no
        if base == 0:
            return None
        return round(self.vote_yes / base * 100, 1)

    @property
    def yes_share(self):
        """찬성 / 전체 표결 기록(찬성·반대·기권·불참)."""
        if self.vote_total == 0:
            return None
        return round(self.vote_yes / self.vote_total * 100, 1)

    @property
    def normalized_title(self):
        return normalize_title(self.title)


def normalize_title(title: str) -> str:
    """'○○법 일부개정법률안(대안)' -> '○○법' for repeat-proposal grouping."""
    import re

    t = re.sub(r"\(대안\)|\(재의\)|일부개정법률안|전부개정법률안|개정법률안|법률안", "", title or "")
    return t.strip()


class Party(models.Model):
    name = models.CharField(primary_key=True, max_length=40)
    color = models.CharField(max_length=16, default="#888888")

    def __str__(self):
        return self.name


class Member(models.Model):
    age = models.SmallIntegerField(db_index=True)
    member_id = models.CharField(max_length=32, db_index=True)
    name = models.CharField(max_length=40)
    party = models.CharField(max_length=40, blank=True)
    district = models.CharField(max_length=80, blank=True)
    gender = models.CharField(max_length=4, blank=True)
    vote_total = models.IntegerField(default=0)
    vote_yes = models.IntegerField(default=0)
    vote_no = models.IntegerField(default=0)
    vote_abstain = models.IntegerField(default=0)
    vote_absent = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["age", "member_id"], name="uniq_member_age_id")
        ]

    @property
    def yes_rate(self):
        base = self.vote_yes + self.vote_no
        if base == 0:
            return None
        return round(self.vote_yes / base * 100, 1)


class PartyVoteStat(models.Model):
    """Aggregate roll-call records per assembly age x party."""

    age = models.SmallIntegerField(db_index=True)
    party = models.CharField(max_length=40, db_index=True)
    color = models.CharField(max_length=16, default="#888888")
    seats = models.IntegerField(default=0)
    vote_total = models.IntegerField(default=0)
    yes = models.IntegerField(default=0)
    no = models.IntegerField(default=0)
    abstain = models.IntegerField(default=0)
    absent = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["age", "party"], name="uniq_party_age")
        ]

    @property
    def yes_share(self):
        if self.vote_total == 0:
            return None
        return round(self.yes / self.vote_total * 100, 1)

    @property
    def yes_rate(self):
        base = self.yes + self.no
        if base == 0:
            return None
        return round(self.yes / base * 100, 1)


class BillPartyVote(models.Model):
    """Per-bill vote breakdown by party (for the detail panel)."""

    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="party_votes")
    party = models.CharField(max_length=40)
    color = models.CharField(max_length=16, default="#888888")
    seats = models.IntegerField(default=0)
    yes = models.IntegerField(default=0)
    no = models.IntegerField(default=0)
    abstain = models.IntegerField(default=0)
    absent = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bill", "party"], name="uniq_bill_party")
        ]
        indexes = [models.Index(fields=["bill", "party"])]


class BillSimilarity(models.Model):
    """Cosine similarity between TF-IDF vectors of two bills."""

    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="sim_out")
    similar = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="sim_in")
    score = models.FloatField(db_index=True)

    class Meta:
        indexes = [models.Index(fields=["bill", "-score"])]
        constraints = [
            models.UniqueConstraint(fields=["bill", "similar"], name="uniq_sim_pair")
        ]
