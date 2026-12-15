"""Pydantic models: every LLM call returns one of these (no free-text parsing)."""
from typing import Literal, Optional
from pydantic import BaseModel, Field


class HiringRequest(BaseModel):
    role: str = Field("", description="Job title/role, e.g. 'Data Analyst'. Empty if not given.")
    location: str = Field("", description="City/state/country. Empty if not given.")
    seniority: Optional[str] = None
    remote: Optional[str] = Field(None, description="remote | on-site | hybrid | any")
    currency: Optional[str] = None
    is_clear: bool = Field(..., description="True only if role AND location are specific enough to search.")
    questions: list[str] = Field(default_factory=list, description="1-3 targeted questions if not clear.")


class SearchPlan(BaseModel):
    country: str = Field(..., description="Adzuna country code, lowercase: in, us, gb, au, ca, de, fr, nl, sg ...")
    title_variants: list[str] = Field(..., description="2-4 job title variants to search")
    where: str = Field("", description="Location string for the API, e.g. 'Bangalore' or 'Texas'")
    max_days_old: int = 30
    target_postings: int = 100


class PostingSkills(BaseModel):
    id: str
    skills: list[str] = Field(default_factory=list, description="Concrete skills/tools/technologies only")


class SkillBatch(BaseModel):
    postings: list[PostingSkills]


class InsightDraft(BaseModel):
    finding: str
    topic: Literal["demand", "salary", "skills", "other"] = Field(
        "other", description="What the finding is about. Code uses it to set the evidence count.")
    skills: list[str] = Field(
        default_factory=list, description="For topic=skills: the skill names the finding is about.")
    postings_behind: int = Field(
        0, description="Your estimate of the postings behind the finding. Code overrides it for "
                       "demand, salary and skills findings.")


class Recommendation(BaseModel):
    job_title: str
    salary_band: str = ""
    top_skills: list[str] = Field(default_factory=list)


class Outlook(BaseModel):
    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class BriefDraft(BaseModel):
    summary: str
    insights: list[InsightDraft]
    job_title: str
    outlook: Outlook


class Insight(BaseModel):
    finding: str
    postings_behind: int
    confidence: Literal["High", "Medium", "Low"]


class RunNotes(BaseModel):
    questions_asked: list[str] = []
    answers_given: list[str] = []
    postings_fetched: int = 0
    postings_analysed: int = 0
    search_retries: int = 0
    assumptions: list[str] = []


class Brief(BaseModel):
    role: str
    location: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendation
    hiring_outlook: Outlook
    run_notes: RunNotes
