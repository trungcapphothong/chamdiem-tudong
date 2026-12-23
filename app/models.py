"""Pydantic schemas for exams, batches, submissions, and settings."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class EssayQuestionConfig(BaseModel):
    number: int = Field(ge=1, le=20)
    title: str = "Câu 1"
    max_score: float = Field(default=2.0, ge=0.0, le=100.0)
    prompt: str = ""
    expected_answer: str = ""
    rubric: str = ""


class PrintedExamQuestionConfig(BaseModel):
    code: str = "Câu 1"
    type: Literal["mcq", "tf", "short", "essay"] = "essay"
    max_score: float = Field(default=1.0, ge=0.0, le=100.0)
    expected_answer: str = ""
    rubric: str = ""


class ExamConfig(BaseModel):
    mcq_count: int = Field(default=12, ge=0, le=40)
    mcq_points_each: float = Field(default=0.25, ge=0.0)
    tf_count: int = Field(default=4, ge=0, le=8)
    tf_scoring: list[float] = Field(default_factory=lambda: [0.1, 0.25, 0.5, 1.0])
    short_count: int = Field(default=4, ge=0, le=6)
    short_points_each: float = Field(default=0.5, ge=0.0)
    essay_questions: list[EssayQuestionConfig] = Field(default_factory=list)
    printed_exam_rubric: str = ""
    printed_exam_questions: list[PrintedExamQuestionConfig] = Field(default_factory=list)


class AnswerKeySet(BaseModel):
    mcq: dict[str, str] = Field(default_factory=dict)
    tf: dict[str, dict[str, str]] = Field(default_factory=dict)
    short: dict[str, str] = Field(default_factory=dict)


class StudentRecord(BaseModel):
    sbd: str
    name: str
    class_name: str = ""


class ExamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="Toán học", max_length=100)
    school_name: str = Field(default="TRƯỜNG TRUNG CẤP PHỔ THÔNG", max_length=200)
    grade_class: str = Field(default="Khối 12", max_length=100)
    mode: Literal["standard_sheet", "printed_exam"] = "standard_sheet"
    pages_per_paper: int = Field(default=2, ge=1, le=12)
    config: ExamConfig = Field(default_factory=ExamConfig)
    answer_keys: dict[str, AnswerKeySet] = Field(default_factory=dict)
    students: dict[str, dict[str, str]] = Field(default_factory=dict)


class ExamUpdate(BaseModel):
    name: str | None = None
    subject: str | None = None
    school_name: str | None = None
    grade_class: str | None = None
    mode: Literal["standard_sheet", "printed_exam"] | None = None
    pages_per_paper: int | None = Field(default=None, ge=1, le=12)
    config: ExamConfig | None = None
    answer_keys: dict[str, AnswerKeySet] | None = None
    students: dict[str, dict[str, str]] | None = None


class SubmissionUpdate(BaseModel):
    sbd: str | None = None
    student_name: str | None = None
    student_class: str | None = None
    exam_code: str | None = None
    status: Literal["graded", "needs_review", "reviewed", "error"] | None = None
    details: dict[str, Any] | None = None
    teacher_note: str | None = None


class SettingsUpdate(BaseModel):
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    scan_inbox_dir: str | None = None
    auto_watch_enabled: bool | None = None
    active_watch_exam_id: str | None = None
    school_name_default: str | None = None
    omr_fill_threshold: float | None = Field(default=None, ge=0.15, le=0.75)
