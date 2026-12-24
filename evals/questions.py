"""The question file: what to ask, and which tool calls a correct run makes."""

import tomllib
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

type Scalar = str | int | bool


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Contains(_Model):
    """Every entry must occur in the argument. ``a|b`` means either one will do."""

    contains: tuple[str, ...]


class Present(_Model):
    """``true``: the argument must be given, with any value. ``false``: it must be left out."""

    present: bool


type Rule = Scalar | tuple[Scalar, ...] | Contains | Present
"""A value, a list of acceptable values, or one of the two rules above."""


class ExpectedCall(_Model):
    tool: str
    args: dict[str, Rule] = {}
    """Arguments not listed here aren't graded. A name ``a|b`` means either argument."""


class AllowedCall(ExpectedCall):
    max: Annotated[int, Field(ge=1)] | None = None
    """Limit on successful calls. ``None``: as many as it likes."""


def _by_name(value: object) -> object:
    return {"tool": value} if isinstance(value, str) else value


class Question(_Model):
    id: str
    group: str
    prompt: str
    expect: tuple[ExpectedCall, ...] = ()
    """Each needs a matching call, in any order. Empty: a correct run needs no tool."""
    allow: tuple[Annotated[AllowedCall, BeforeValidator(_by_name)], ...] = (
        AllowedCall(tool="list_sources"),
    )
    """Calls that may be made as well. A tool's name allows any call to it."""
    max_calls: Annotated[int, Field(ge=1)] | None = None
    """Limit on successful calls, not counting those to ``allow``."""
    gap: str | None = None
    """The missing server feature that this question needs. Scored separately."""
    note: str | None = None


class QuestionFile(_Model):
    question: tuple[Question, ...]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> "QuestionFile":
        ids = [q.id for q in self.question]
        if len(ids) != len(set(ids)):
            raise ValueError("question ids must be unique")
        return self


def load_questions(path: Path) -> tuple[Question, ...]:
    return QuestionFile.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).question
