"""Public historical leads are deliberately separate from diagnosis evidence."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["huggingface", "keyword", "disabled"]


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    threshold: float = Field(default=0.2, ge=0, le=1, allow_inf_nan=False)
    failure_domain: str | None = Field(default=None, max_length=100)
    exclude_investigation_id: str | None = Field(default=None, max_length=120)


class Entry(BaseModel):
    incident_id: str
    investigation_id: str
    failure_domain: str
    symptoms: str
    root_cause: str
    evidence_summary: str
    recommendation: str
    option_id: str
    validation_results: str
    review_status: Literal["approved"]
    model_version: str
    embedding_version: str
    timestamp: str
    source: str

    @property
    def document(self) -> str:
        return f"{self.failure_domain} {self.symptoms} {self.root_cause} {self.evidence_summary}"


class Match(Entry):
    similarity: float = Field(ge=0, le=1)
    comparison: str = "Requires a current investigation."
    current_evidence_ids: list[str] = Field(default_factory=list)


class History(BaseModel):
    timestamp: str
    mode: Mode
    result_count: int
    latency_ms: float


class Results(BaseModel):
    mode: Mode
    model: str
    results: list[Match] = Field(default_factory=list)
    latency_ms: float = 0
    caveat: str = "Historical leads only. Similarity is not diagnostic confidence or evidence."


class Status(BaseModel):
    mode: Mode
    model: str
    model_version: str
    embedding_version: str
    indexed_count: int
    index_health: str
    history: list[History]
