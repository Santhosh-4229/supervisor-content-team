"""Shared state schema. Every node reads from and writes to one ContentState dict."""

import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field


Worker = Literal["researcher", "writer", "editor", "seo", "FINISH"]


class ContentState(TypedDict, total=False):
    """The single source of truth passed between every node."""

    topic: str
    research: str
    draft: str
    edited: str
    seo: dict
    editor_verdict: str
    editor_feedback: str
    revision_count: int
    next: str
    step: int
    history: Annotated[list[str], operator.add]


class Route(BaseModel):
    """Structured routing decision the supervisor LLM must produce."""

    next: Worker = Field(
        description="Which agent runs next, or FINISH when the article is done."
    )

    reason: str = Field(
        description="One short sentence explaining the choice."
    )