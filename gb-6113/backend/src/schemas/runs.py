from pydantic import BaseModel, Field
from src.constants.handoff_state import HandoffState
from src.constants.job_state import JobState


class RunInput(BaseModel):
    parameter: int = Field(strict=True, ge=1)


class RunEntry(BaseModel):
    id: int
    case_id: int
    case_title: str
    status: JobState
    parameter: int
    actor: str
    created_at: int
    finished_at: int | None
    result: dict | None
    failure: str | None
    digest: str | None
    snapshot_seq: int | None
    handoff: HandoffState
    handoff_reason: str | None
