"""Word maturity scoring and selection.

Maimemo does not expose a maturity number directly, so we derive one
from study_count, last_response, and tags. The score is purely a
heuristic to decide which words to drill in tutoring.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from momo.client import MaimemoClient, StudyRecord


# Per the API docs: FAMILIAR/VAGUE/FORGET/WELL_FAMILIAR/CANCEL_WELL_FAMILIAR.
RESPONSE_SCORE: dict[str, float] = {
    "WELL_FAMILIAR": 1.0,
    "FAMILIAR": 0.75,
    "VAGUE": 0.35,
    "FORGET": 0.0,
    "CANCEL_WELL_FAMILIAR": 0.5,
}
NEVER_REVIEWED_SCORE = 0.4
STUDY_COUNT_CAP = 6

WELL_FAMILIAR_TAG = "WELL_FAMILIAR"
STICKING_TAG = "STICKING"


def maturity_score(record: StudyRecord) -> float:
    """Return 0.0–1.0. Higher means better known.

    - WELL_FAMILIAR tag → 1.0 (user marked it mastered)
    - STICKING tag → 0.1 (顽固词, top priority for practice)
    - else: 60% last_response + 40% capped study_count
    """
    if WELL_FAMILIAR_TAG in record.tags:
        return 1.0
    if STICKING_TAG in record.tags:
        return 0.1
    resp = RESPONSE_SCORE.get(record.last_response or "", NEVER_REVIEWED_SCORE)
    count = min(record.study_count, STUDY_COUNT_CAP) / STUDY_COUNT_CAP
    return round(0.6 * resp + 0.4 * count, 2)


def maturity_band(score: float) -> str:
    if score >= 0.8:
        return "mature"
    if score >= 0.5:
        return "developing"
    if score >= 0.25:
        return "fragile"
    return "weak"


@dataclass(frozen=True)
class WordSnapshot:
    spelling: str
    voc_id: str
    maturity: float
    band: str
    study_count: int
    last_response: str | None
    last_study_date: datetime | None
    next_study_date: datetime | None
    is_new_today: bool | None
    tags: list[str]


def _snapshot_from_record(record: StudyRecord, *, is_new_today: bool | None) -> WordSnapshot:
    score = maturity_score(record)
    return WordSnapshot(
        spelling=record.spelling,
        voc_id=record.voc_id,
        maturity=score,
        band=maturity_band(score),
        study_count=record.study_count,
        last_response=record.last_response,
        last_study_date=record.last_study_date,
        next_study_date=record.next_study_date,
        is_new_today=is_new_today,
        tags=list(record.tags),
    )


def snapshot_today(client: MaimemoClient) -> list[WordSnapshot]:
    """Pull today's items and enrich with maturity from study records."""
    items = client.today_items()
    if not items:
        return []
    records_by_id = {
        r.voc_id: r
        for r in client.study_records(voc_ids=[i.voc_id for i in items])
    }
    snapshots: list[WordSnapshot] = []
    for item in items:
        record = records_by_id.get(item.voc_id)
        if record is None:
            score = NEVER_REVIEWED_SCORE
            snapshots.append(WordSnapshot(
                spelling=item.spelling,
                voc_id=item.voc_id,
                maturity=score,
                band=maturity_band(score),
                study_count=0,
                last_response=item.first_response,
                last_study_date=None,
                next_study_date=None,
                is_new_today=item.is_new,
                tags=[],
            ))
        else:
            snapshots.append(_snapshot_from_record(record, is_new_today=item.is_new))
    return snapshots


def weakest(snapshots: list[WordSnapshot], *, limit: int = 10) -> list[WordSnapshot]:
    """Lowest-maturity words first, tie-broken alphabetically."""
    return sorted(snapshots, key=lambda s: (s.maturity, s.spelling))[:limit]


def stuck(snapshots: list[WordSnapshot]) -> list[WordSnapshot]:
    """Words tagged STICKING — 顽固词."""
    return [s for s in snapshots if STICKING_TAG in s.tags]
