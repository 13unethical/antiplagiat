import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, model_validator


class MatchOut(BaseModel):
    id: uuid.UUID
    start_char: int
    end_char: int
    matched_text: str
    source_title: str
    source_url: Optional[str]
    source_lang: str
    match_kind: str
    score: float
    created_at: datetime
    # web | publication | repo — тип источника (не match_kind)
    source_type: Optional[str] = None

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _fill_source_type(self):
        if not self.source_type:
            from app.services.report_sources import resolve_source_type
            self.source_type = resolve_source_type(self.match_kind, self.source_url)
        return self
