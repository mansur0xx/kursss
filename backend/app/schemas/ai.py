from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.question import QuestionRead


class AIQuestionItem(BaseModel):
    text: str = Field(min_length=1)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_index: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_correct_index(self) -> "AIQuestionItem":
        if self.correct_index >= len(self.options):
            raise ValueError("correct_index нұсқалар шегінен шығып кетті")
        return self


class GenerateRequest(BaseModel):
    text: str = Field(min_length=50, max_length=6000)
    count: int = Field(default=3, ge=1, le=10)
    language: Literal["kk", "ru", "en"] = "kk"


class GeneratedQuestions(BaseModel):
    questions: list[AIQuestionItem]


class GenerateResponse(BaseModel):
    source: Literal["ai", "fallback", "cache"]
    model: str | None = None
    questions: list[AIQuestionItem]
    warning: str | None = None


class GenerateQuestionsRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=200)
    count: int = Field(default=3, ge=1, le=10)
    language: str = Field(default="kk", min_length=2, max_length=10)


class GenerateQuestionsResponse(BaseModel):
    quiz_id: int
    source: str
    warning: str | None = None
    questions: list[QuestionRead]


class AIJobCreate(BaseModel):
    quiz_id: int = Field(..., ge=1)
    topic: str = Field(..., min_length=2, max_length=200)
    count: int = Field(default=3, ge=1, le=10)
    language: str = Field(default="kk", min_length=2, max_length=10)


class AIJobAccepted(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str


class AIJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    quiz_id: int
    topic: str
    count: int
    language: str
    status: str
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
