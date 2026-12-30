import hashlib
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

VERSION = "0.1.0b1"


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    max_steps: int = Field(12, ge=0, le=50)
    max_attempts: int = Field(3, ge=0, le=10)
    command_timeout_seconds: int = Field(120, ge=1, le=600)
    run_timeout_seconds: int = Field(1800, ge=1, le=3600)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    test: str = Field(min_length=1, max_length=8000)


class Provider(Protocol):
    def complete(self, request: dict, timeout: float) -> Proposal: ...


class Case(BaseModel):
    id: str
    status: Literal["pass", "fail", "error", "skip", "xfail", "xpass"]
    duration_ms: int
    location: str | None = None
    signature: str | None = None


class Run(BaseModel):
    schema_version: int = 1
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    created_at: str = Field(default_factory=now)
    finished_at: str | None = None
    repo_id: str
    commit: str | None = None
    dirty: bool | None = None
    version: str = VERSION
    mode: Literal["analyze", "repair"] = "analyze"
    runner: str
    provider: str | None = None
    model: str | None = None
    config_hash: str
    budget: Budget
    status: Literal[
        "RUNNING", "BLOCKED", "FAILED", "PASSED", "CANCELLED", "INCONCLUSIVE"
    ] = "RUNNING"
    reason: str = ""
    events: list[dict] = []
    verdict: (
        Literal["VERIFIED", "REJECTED", "INCONCLUSIVE", "NEEDS_REVIEW", "CANCELLED"]
        | None
    ) = None
    candidate_diff: str | None = None
    regression: list[Case] = []
    challenger: list[Case] = []
    reproduction: list[Case] = []
    diagnosis: dict = {}
    environment: dict = {}
    cases: list[Case] = []
    artifacts: list[dict] = []
