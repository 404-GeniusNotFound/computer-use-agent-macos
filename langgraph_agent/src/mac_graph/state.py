"""Everything the graph remembers between nodes."""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field


class Element(BaseModel):
    """One control the agent can use, as read from the live page."""

    index: int
    tag: str
    label: str
    value: str = ""
    x: float
    y: float


class Observation(BaseModel):
    url: str = ""
    title: str = ""
    text: str = ""
    elements: list[Element] = Field(default_factory=list)

    def element(self, index: int | None) -> Element | None:
        return next((e for e in self.elements if e.index == index), None)


class Decision(BaseModel):
    """The one next step the model picks. The graph, not the model, runs it."""

    action: Literal["click", "type", "done", "give_up"]
    element: int | None = Field(None, description="Index of the element to use")
    text: str = Field("", description="Text to type, for action 'type'")
    evidence: str = Field("", description="For 'done': words copied exactly from the page that prove the goal is met")
    reason: str = Field("", description="One short sentence")


class AgentState(TypedDict, total=False):
    goal: str
    url: str
    observation: Observation
    decision: Decision
    before: Observation
    tool_error: str
    diagnosis: str
    known: str  # what the knowledge graph says about this page
    transient: bool  # the run failed for a reason worth trying again
    attempts: int
    steps: int
    status: Literal["running", "done", "failed", "declined"]
    answer: str
    log: Annotated[list[str], operator.add]
