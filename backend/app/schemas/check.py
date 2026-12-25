import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel

from app.schemas.match import MatchOut


class CheckOut(BaseModel):
    id: uuid.UUID
    filename: str
    file_size: int
    status: str
    work_title: Optional[str] = None
    student_name: Optional[str] = None
    student_id: Optional[str] = None
    group_name: Optional[str] = None
    word_count: Optional[int]
    language: Optional[str]
    similarity_percent: Optional[float]
    similarity_sources_count: Optional[int]
    ai_percent: Optional[float] = None
    ai_model_version: Optional[str] = None
    # Язык без замера FPR — UI не показывает крупный % как основной результат
    ai_experimental: bool = False
    # Для API-клиентов (Researcher.uz и др.): явная пометка + версия модели
    ai_disclaimer: Optional[str] = None
    flagged_percent: Optional[float] = None
    mt_flag: Optional[bool] = None
    mt_percent: Optional[float] = None
    stylometry_score: Optional[float] = None
    stylometry_prev_count: Optional[int] = None
    internet_percent: Optional[float] = None
    repo_percent: Optional[float] = None
    save_to_repository: bool = False
    excluded_sources: list = []
    exclude_quotes: bool = False
    exclude_bibliography: bool = True
    min_match_words: int = 8
    flag_count: int = 0
    web_search_status: Optional[str] = None
    web_search_note: Optional[str] = None
    origin: str = "org"
    billing: Optional[str] = None
    credits_charged: int = 0
    # Для незавершённых: 0 — уже обрабатывается, N — перед ней N проверок
    queue_position: Optional[int] = None
    eta_seconds: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class FlagOut(BaseModel):
    id: uuid.UUID
    type: str
    severity: str
    count: int
    details: dict

    model_config = {"from_attributes": True}


class MTSegmentOut(BaseModel):
    id: uuid.UUID
    start_char: int
    end_char: int
    probability: float
    mt_kind: str

    model_config = {"from_attributes": True}


class WebSearchHitOut(BaseModel):
    id: uuid.UUID
    query_text: str
    url: str
    fetched_at: datetime
    match_excerpt: str
    score: float
    source_title: Optional[str] = None

    model_config = {"from_attributes": True}


class CheckDetailOut(CheckOut):
    ai_highlight_allowed: bool = True
    ai_sections: list[dict] = []
    ai_spans: list[list[int]] = []
    flags: list[FlagOut] = []
    matches: list[MatchOut] = []
    mt_segments: list[MTSegmentOut] = []
    web_hits: list[WebSearchHitOut] = []
    text_preview: Optional[str] = None
    full_text: Optional[str] = None
    ocr_used: bool = False
