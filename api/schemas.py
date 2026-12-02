"""Request and response schemas for the HTTP API."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from src.predict import MAX_MESSAGE_LENGTH

MAX_BATCH = 50
MAX_BATCH_CHARACTERS = 200_000


# ---------------------------------------------------------------------------
# Response / request models
# ---------------------------------------------------------------------------
class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class HealthResponse(BaseModel):
    status: str = "ok"
    model_loaded: bool
    model_version: str | None = None


class ReadinessResponse(BaseModel):
    status: str = "ready"
    model_loaded: bool
    model_version: str | None = None


def _reject_blank(value: str) -> str:
    # Kept unstripped: highlight offsets must align with the original message.
    if not value.strip():
        raise ValueError("message must not be blank")
    return value


MessageText = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_MESSAGE_LENGTH),
    AfterValidator(_reject_blank),
]


class PredictRequest(BaseModel):
    message: MessageText = Field(..., description="SMS message to classify")


class BatchRequest(BaseModel):
    messages: list[MessageText] = Field(
        ...,
        min_length=1,
        max_length=MAX_BATCH,
        description=f"1 to {MAX_BATCH} SMS messages (one per item)",
    )

    @model_validator(mode="after")
    def _check_total_characters(self) -> BatchRequest:
        total = sum(len(message) for message in self.messages)
        if total > MAX_BATCH_CHARACTERS:
            raise ValueError(
                f"Batch is limited to {MAX_BATCH_CHARACTERS} total characters; received {total}. "
                "Split the messages into smaller requests."
            )
        return self


class PredictResponse(BaseModel):
    prediction: str
    probability: float = Field(
        description="Score for the returned prediction label; use probability_calibrated to interpret it."
    )
    probability_calibrated: bool = Field(
        description=(
            "Whether the score is calibrated against the artifact's training labels AND "
            "real-data calibration verification has met the registered bar "
            "(held-out ECE <= 0.05 with >= 30 samples per populated bin; see docs/ROADMAP.md) — "
            "artifacts trained before 2026-11-28 may report true on the first clause alone."
        )
    )
    flags: list[str]
    decision_threshold: float
    model_version: str
    model_path: Literal["linear", "ensemble"] = Field(
        description=(
            "Inference path used for this result; ensemble means the optional transformer handled an uncertain score."
        )
    )


class Match(BaseModel):
    type: str
    text: str
    start: int
    end: int


class AnalyzeResponse(BaseModel):
    message: str
    prediction: str
    spam_probability: float = Field(
        description="Model score for the spam label; it does not estimate probability of fraud."
    )
    probability_calibrated: bool = Field(
        description=(
            "Whether the score is calibrated against the artifact's training labels AND "
            "real-data calibration verification has met the registered bar "
            "(held-out ECE <= 0.05 with >= 30 samples per populated bin; see docs/ROADMAP.md) — "
            "artifacts trained before 2026-11-28 may report true on the first clause alone."
        )
    )
    probability: float = Field(description="Score for the returned prediction label; retained for compatibility.")
    decision_threshold: float
    suspicious_threshold: float
    margin: float = Field(description="Absolute distance between the spam score and the decision threshold.")
    confidence: str = Field(
        description="Heuristic confidence band based on threshold distance; it is not probability calibration."
    )
    risk_band: str
    flags: list[str]
    matches: list[Match]
    brands: list[str]
    model_version: str
    model_path: Literal["linear", "ensemble"] = Field(
        description=(
            "Inference path used for this result; ensemble means the optional transformer handled an uncertain score."
        )
    )


class BatchResponse(BaseModel):
    count: int
    results: list[AnalyzeResponse]
    model_version: str = Field(description="Model identity for the first result; inspect each result for its identity.")
    decision_threshold: float = Field(description="Decision threshold for the first result only.")
    metadata_scope: Literal["first_result"] = Field(
        description=(
            "Top-level model_version and decision_threshold describe results[0]; per-result fields are authoritative."
        )
    )


class FeedbackRequest(BaseModel):
    """Minimal anonymous report; deliberately rejects message/text fields."""

    model_config = ConfigDict(extra="forbid")

    model_version: str = Field(..., min_length=1, max_length=120)
    predicted_label: Literal["ham", "spam"]
    expected_label: Literal["ham", "spam"]
    category: Literal["otp", "bank_alert", "delivery", "personal", "prize_scam", "phishing", "other"] = "other"

    @model_validator(mode="after")
    def _must_report_a_difference(self) -> FeedbackRequest:
        if self.predicted_label == self.expected_label:
            raise ValueError("Feedback is only accepted when the expected label differs from the prediction.")
        return self


class FeedbackResponse(BaseModel):
    status: Literal["received"]
    report_id: str
    message: str


class DonationRequest(BaseModel):
    """Explicitly consented local contribution; hints are not verified labels."""

    model_config = ConfigDict(extra="forbid")

    message: MessageText
    label_hint: Literal["ham", "spam"] | None = None
    language: str | None = Field(default=None, min_length=2, max_length=16, pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    consent: bool = Field(strict=True)
    authorized_to_share: bool = Field(strict=True)
    model_research_consent: bool = Field(default=False, strict=True)
    notice_version: str = Field(..., min_length=1, max_length=64)
    submission_key: str | None = Field(default=None, min_length=32, max_length=32, pattern=r"^[a-f0-9]{32}$")


class DonationWithdrawalRequest(BaseModel):
    """Withdrawal capability is sent in a body so server access logs cannot capture it in a URL."""

    model_config = ConfigDict(extra="forbid")

    record_id: str = Field(..., min_length=1, max_length=64)


class DonationResponse(BaseModel):
    status: Literal["received"]
    record_id: str
    retention_days: int
    notice_version: str


_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse, "description": "Request validation failed"},
    408: {"model": ErrorResponse, "description": "Request body upload timed out"},
    413: {"model": ErrorResponse, "description": "Request body too large"},
    429: {"model": ErrorResponse, "description": "Request rate exceeded"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
    503: {"model": ErrorResponse, "description": "Model, request protection, or service capacity unavailable"},
}
