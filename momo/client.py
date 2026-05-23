"""Thin client for the Maimemo Open API.

Reference: https://open.maimemo.com/open
Rate limits: 20 req / 10s, 40 / 60s, 2000 / 5h.
Auth: pass token=... or set MAIMEMO_TOKEN.

Endpoints implemented:
  - POST /api/v1/study/get_study_progress
  - POST /api/v1/study/get_today_items
  - POST /api/v1/study/query_study_records
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Self

import httpx


BASE_URL = "https://open.maimemo.com/open"
DEFAULT_TIMEOUT = 15.0


@dataclass(frozen=True)
class Progress:
    finished: int
    total: int
    study_time_ms: int

    @property
    def study_minutes(self) -> float:
        return round(self.study_time_ms / 60_000, 1)


@dataclass(frozen=True)
class TodayItem:
    voc_id: str
    spelling: str
    order: int
    first_response: str | None
    is_new: bool
    is_finished: bool


@dataclass(frozen=True)
class StudyRecord:
    voc_id: str
    spelling: str
    add_date: datetime | None
    first_study_date: datetime | None
    last_study_date: datetime | None
    next_study_date: datetime | None
    last_response: str | None
    study_count: int
    tags: list[str] = field(default_factory=list)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


class MaimemoApiError(RuntimeError):
    """Raised when the Maimemo API returns a non-2xx response."""


class MaimemoClient:
    def __init__(self, token: str | None = None, *, timeout: float = DEFAULT_TIMEOUT):
        token = token or os.environ.get("MAIMEMO_TOKEN")
        if not token:
            raise RuntimeError(
                "Maimemo token missing. Set MAIMEMO_TOKEN or pass token=."
            )
        self._http = httpx.Client(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        resp = self._http.post(path, json=body or {})
        if resp.status_code >= 400:
            raise MaimemoApiError(
                f"{resp.status_code} {resp.reason_phrase} on {path}: {resp.text[:300]}"
            )
        return resp.json()

    def progress(self) -> Progress:
        data = self._post("/api/v1/study/get_study_progress")["progress"]
        return Progress(
            finished=data["finished"],
            total=data["total"],
            study_time_ms=data["study_time"],
        )

    def today_items(
        self,
        *,
        is_finished: bool | None = None,
        is_new: bool | None = None,
        voc_ids: list[str] | None = None,
        spellings: list[str] | None = None,
        limit: int = 1000,
    ) -> list[TodayItem]:
        body: dict[str, Any] = {"limit": limit}
        if is_finished is not None:
            body["is_finished"] = is_finished
        if is_new is not None:
            body["is_new"] = is_new
        if voc_ids:
            body["voc_ids"] = voc_ids
        elif spellings:
            body["spellings"] = spellings
        data = self._post("/api/v1/study/get_today_items", body)
        return [
            TodayItem(
                voc_id=row["voc_id"],
                spelling=row["voc_spelling"],
                order=row.get("order", 0),
                first_response=row.get("first_response"),
                is_new=row.get("is_new", False),
                is_finished=row.get("is_finished", False),
            )
            for row in data.get("today_items", [])
        ]

    def study_records(
        self,
        *,
        voc_ids: list[str] | None = None,
        spellings: list[str] | None = None,
        next_study_start: datetime | None = None,
        next_study_end: datetime | None = None,
        limit: int = 1000,
    ) -> list[StudyRecord]:
        body = self._records_body(
            voc_ids=voc_ids,
            spellings=spellings,
            next_study_start=next_study_start,
            next_study_end=next_study_end,
            limit=limit,
            as_count=False,
        )
        data = self._post("/api/v1/study/query_study_records", body)
        return [
            StudyRecord(
                voc_id=row["voc_id"],
                spelling=row["voc_spelling"],
                add_date=_parse_dt(row.get("add_date")),
                first_study_date=_parse_dt(row.get("first_study_date")),
                last_study_date=_parse_dt(row.get("last_study_date")),
                next_study_date=_parse_dt(row.get("next_study_date")),
                last_response=row.get("last_response"),
                study_count=row.get("study_count", 0),
                tags=list(row.get("tags") or []),
            )
            for row in data.get("records", [])
        ]

    def study_records_count(
        self,
        *,
        next_study_start: datetime | None = None,
        next_study_end: datetime | None = None,
    ) -> int:
        body = self._records_body(
            next_study_start=next_study_start,
            next_study_end=next_study_end,
            as_count=True,
        )
        return self._post("/api/v1/study/query_study_records", body).get("count", 0)

    @staticmethod
    def _records_body(
        *,
        voc_ids: list[str] | None = None,
        spellings: list[str] | None = None,
        next_study_start: datetime | None = None,
        next_study_end: datetime | None = None,
        limit: int = 1000,
        as_count: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"limit": limit, "as_count": as_count}
        if voc_ids:
            body["voc_ids"] = voc_ids
        elif spellings:
            body["spellings"] = spellings
        if next_study_start or next_study_end:
            window: dict[str, str] = {}
            if next_study_start:
                window["start"] = next_study_start.isoformat()
            if next_study_end:
                window["end"] = next_study_end.isoformat()
            body["next_study_date"] = window
        return body
