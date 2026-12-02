"""Reference resolution request and response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ResolutionState = Literal["resolved", "ambiguous", "unresolved"]


class ReferenceRequest(BaseModel):
    """A reference to resolve inside the project in the URL."""

    model_config = ConfigDict(extra="forbid")

    reference: str = Field(
        min_length=1,
        max_length=1000,
        description=(
            "Document id, path, filename, title, alias, or 'path#Heading'."
        ),
    )
    max_hops: int = Field(
        default=1,
        ge=1,
        le=3,
        description="How many explicit document links to follow.",
    )

    @field_validator("reference")
    @classmethod
    def _strip(cls, value: str) -> str:
        reference = value.strip()
        if not reference:
            raise ValueError("reference must not be blank")
        return reference


class ReferenceDocument(BaseModel):
    id: str
    file_path: str
    filename: str
    title: str | None = None


class ReferenceHopModel(BaseModel):
    reference: str
    state: ResolutionState
    matched_by: str | None = None
    file_path: str | None = None
    heading: str | None = None


class ReferenceResponse(BaseModel):
    reference: str
    state: ResolutionState
    matched_by: str | None = None
    heading: str | None = None
    document: ReferenceDocument | None = None
    candidates: list[ReferenceDocument] = Field(default_factory=list)
    hops: list[ReferenceHopModel] = Field(default_factory=list)
    stopped: str
