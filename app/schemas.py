from typing import Literal, Optional

from pydantic import BaseModel, Field

Seniority = Literal["intern", "junior", "senior", "lead"]


class JobSearchArgs(BaseModel):
    """Validated structured form of a messy user query. The LLM fills this via tool-use."""
    query: str = Field(description="Free-text description of the role: titles, domain, keywords.")
    location: Optional[str] = Field(None, description="City/country, e.g. 'Bangalore'. Null if unspecified.")
    remote: Optional[bool] = Field(None, description="True if user wants remote only; null if no preference.")
    seniority: Optional[Seniority] = Field(None, description="'intern' for internships, 'junior' for 0-2 years.")
    skills: list[str] = Field(default_factory=list, description="Technologies/skills, e.g. ['python', 'sql'].")
    min_salary_usd: Optional[int] = Field(None, ge=0, description="Minimum annual salary in USD, if stated.")
    exclude_unpaid: bool = Field(False, description="True if user rules out unpaid/volunteer roles.")
    limit: int = Field(10, ge=1, le=20)


class PreferencesPatch(BaseModel):
    """Durable preferences. Provided fields REPLACE stored values (send full lists)."""
    locations: Optional[list[str]] = None
    remote: Optional[bool] = None
    seniority: Optional[Seniority] = None
    skills: Optional[list[str]] = None
    min_salary_usd: Optional[int] = Field(None, ge=0)
    exclude_unpaid: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=500)


class FeedbackIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    job_id: int
    event_type: Literal["impression", "click", "save", "dismiss"]


class ChatIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
