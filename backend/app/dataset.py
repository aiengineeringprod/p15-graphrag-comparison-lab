"""Loads and validates the versioned benchmark dataset. Gold answers never leave the backend."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

DATASET_PATH = Path(__file__).resolve().parent / "fixtures" / "benchmark_v1.json"


class Entity(BaseModel):
    name: str
    aliases: list[str] = Field(default_factory=list)


class Document(BaseModel):
    doc_id: str = Field(pattern=r"^[a-z0-9-]{3,64}$")
    title: str
    text: str = Field(min_length=10, max_length=4000)


class Question(BaseModel):
    question_id: str = Field(pattern=r"^q\d{2}$")
    text: str
    category: str
    answerable: bool
    gold_terms: list[str]
    gold_docs: list[str]
    forbidden_terms: list[str] = Field(default_factory=list)


class Dataset(BaseModel):
    version: str
    description: str
    entities: list[Entity]
    documents: list[Document]
    questions: list[Question]
    sha256: str = ""

    @model_validator(mode="after")
    def check_consistency(self) -> "Dataset":
        doc_ids = [doc.doc_id for doc in self.documents]
        question_ids = [question.question_id for question in self.questions]
        if len(set(doc_ids)) != len(doc_ids):
            raise ValueError("document ids must be unique")
        if len(set(question_ids)) != len(question_ids):
            raise ValueError("question ids must be unique")
        for question in self.questions:
            missing = set(question.gold_docs) - set(doc_ids)
            if missing:
                raise ValueError(f"{question.question_id} cites unknown documents")
            if question.answerable != bool(question.gold_terms):
                raise ValueError(f"{question.question_id}: answerable must match gold_terms")
            if question.answerable != bool(question.gold_docs):
                raise ValueError(f"{question.question_id}: answerable must match gold_docs")
        return self

    def question(self, question_id: str) -> Question | None:
        return next((item for item in self.questions if item.question_id == question_id), None)


def load_dataset(path: Path = DATASET_PATH) -> Dataset:
    raw = path.read_bytes()
    dataset = Dataset.model_validate(json.loads(raw))
    return dataset.model_copy(update={"sha256": hashlib.sha256(raw).hexdigest()})


@lru_cache(maxsize=1)
def default_dataset() -> Dataset:
    return load_dataset()
