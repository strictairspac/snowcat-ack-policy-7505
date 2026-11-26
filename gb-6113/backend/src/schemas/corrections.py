from pydantic import BaseModel, Field, field_validator

from src.constants.job_state import JobState
from src.utils.serial import canonical_json


class CorrectionInput(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    reason: str = Field(default="", max_length=420)
    payload: dict

    @field_validator("title")
    @classmethod
    def check_title(cls, title):
        if len(title.strip()) < 2:
            raise ValueError("请输入至少两个字符的名称")
        return title.strip()

    @field_validator("payload")
    @classmethod
    def check_size(cls, payload):
        if len(canonical_json(payload)) > 750_000:
            raise ValueError("剧本数据不能超过 750 KB")
        return payload


class CorrectionEntry(CorrectionInput):
    id: int
    seq: int
    actor: str
    created_at: int
    affected_runs: int = 0


class RecomputeEntry(BaseModel):
    id: int
    correction_id: int
    correction_seq: int
    run_id: int
    status: JobState
    affected: bool
    changed_codes: list[str] | None
    digest: str | None
    failure: str | None
    actor: str
    created_at: int
    finished_at: int | None
