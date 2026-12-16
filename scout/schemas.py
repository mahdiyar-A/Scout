import json
from typing import Literal
from pydantic import BaseModel, Field

RUBRIC = {'need_evidence': 30, 'segment_match': 20, 'ability_to_buy': 20, 'timing_trigger': 15, 'reachability': 15}

class ProductProfile(BaseModel):
    name: str
    one_liner: str
    problem: str
    buyer_type: Literal['b2b', 'b2c', 'b2b2c', 'unclear']
    target_customers: list[str] = Field(default_factory=list)
    price_signal: str = 'unknown'
    geography: str = 'unknown'
    constraints: list[str] = Field(default_factory=list)
    proof_points: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list, max_length=3)

class Segment(BaseModel):
    id: str
    name: str
    why: str
    playbook: str | None = None
    buyer_roles: list[str] = Field(default_factory=list)
    buying_signals: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    challenge_questions: list[str] = Field(default_factory=list)

class Evidence(BaseModel):
    source_id: str
    url: str
    title: str
    snippet: str

class Candidate(BaseModel):
    id: str
    name: str
    website: str
    domain: str
    country: str = 'unknown'
    size_hint: str = 'unknown'
    segment_id: str
    evidence: list[Evidence] = Field(default_factory=list)
    status: Literal['kept', 'dropped'] = 'kept'
    drop_reason: str | None = None
    # Deep-pipeline fields (all optional, filled when a source knows them)
    legal_name: str | None = None
    registry_id: str | None = None          # e.g. 'FR-SIREN:123456789', 'UK-CH:01234567', 'WD:Q42'
    city: str | None = None
    headcount_band: str | None = None       # normalised: '1-9','10-49','50-249','250-999','1000+'
    founded: str | None = None
    industry_code: str | None = None        # e.g. NAF 41.20B, SIC 41201
    sources: list[str] = Field(default_factory=list)   # which providers found it: 'registry:fr', 'web:ddg', ...
    verification: list[str] = Field(default_factory=list)  # checks passed/failed, human readable

class RubricScore(BaseModel):
    criterion: Literal['need_evidence', 'segment_match', 'ability_to_buy', 'timing_trigger', 'reachability']
    score: float = Field(ge=0)
    max: float = Field(gt=0)
    evidence_ids: list[str] = Field(default_factory=list)
    reasoning: str

class FitAssessment(BaseModel):
    candidate_id: str
    scores: list[RubricScore]
    total: float = Field(ge=0, le=100)
    devils_advocate: str
    confidence: Literal['low', 'medium', 'high']
    unsupported_claims: list[str] = Field(default_factory=list)
    is_competitor: bool = False

class FitPoint(BaseModel):
    point: str
    source_ids: list[str]

class Brief(BaseModel):
    candidate_id: str
    company: str
    who_they_are: str
    why_fit: list[FitPoint]
    pain_and_trigger: str
    likely_buyer_role: str
    opening_angle: str
    validation_questions: list[str]
    risks: list[str]
    sources: list[Evidence]

class LLMCall(BaseModel):
    provider: str
    model: str
    tier: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0
    ok: bool = False
    error: str | None = None

class RunTrace(BaseModel):
    calls: list[LLMCall] = Field(default_factory=list)
    searches: list[str] = Field(default_factory=list)
    pages: list[str] = Field(default_factory=list)
    def totals(self) -> dict[str, int]:
        return {'llm_calls': len(self.calls), 'searches': len(self.searches), 'pages': len(self.pages), 'tokens_in': sum(c.tokens_in for c in self.calls), 'tokens_out': sum(c.tokens_out for c in self.calls)}

def schema_prompt(model_cls: type[BaseModel]) -> str:
    return json.dumps(model_cls.model_json_schema(), separators=(',', ':'))
