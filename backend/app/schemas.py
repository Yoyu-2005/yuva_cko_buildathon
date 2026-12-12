from typing import Literal

from pydantic import BaseModel, Field, field_validator

ClaimType = Literal["accident", "theft", "flood", "glass"]
CauseType = Literal[
    "collision",
    "theft",
    "fire",
    "flood",
    "natural_calamity",
    "mechanical_breakdown",
    "electrical_breakdown",
    "wear_and_tear",
]
PartType = Literal["plastic", "rubber", "fibreglass", "glass", "paint", "labour", "metal", "total"]


class Declarations(BaseModel):
    driver_had_valid_licence: bool = True
    alcohol_involved: bool = False
    commercial_use: bool = False
    cause: CauseType = "collision"

    @field_validator("cause", mode="before")
    @classmethod
    def _normalise_cause(cls, value):
        return str(value or "collision").strip().lower()


class EstimateLine(BaseModel):
    item: str = ""
    part_type: PartType
    amount_inr: int = Field(gt=0)

    @field_validator("part_type", mode="before")
    @classmethod
    def _normalise_part_type(cls, value):
        return str(value or "").strip().lower()


class CustomGarage(BaseModel):
    name: str = ""
    address: str | None = None
    phone: str | None = None


class PreviewIn(BaseModel):
    claim_type: ClaimType
    incident_date: str
    reported_at: str | None = None
    garage_id: str | None = None
    custom_garage: CustomGarage | None = None
    description: str = ""
    declarations: Declarations = Field(default_factory=Declarations)
    documents_submitted: list[str] = Field(default_factory=list)
    estimate: list[EstimateLine] = Field(default_factory=list)

    @field_validator("claim_type", mode="before")
    @classmethod
    def _normalise_claim_type(cls, value):
        return str(value or "").strip().lower()

    @field_validator("documents_submitted", mode="before")
    @classmethod
    def _normalise_documents(cls, value):
        return [str(doc).strip().upper() for doc in (value or [])]


class FileClaimIn(PreviewIn):
    pass


class ContractClaimIn(PreviewIn):
    claim_id: str = Field(min_length=1, max_length=40)
    policy_no: str

    @field_validator("claim_id", mode="before")
    @classmethod
    def _normalise_claim_id(cls, value):
        text = str(value or "").strip()
        if not text:
            raise ValueError("claim_id is required.")
        return text


class SessionIn(BaseModel):
    policy_no: str
    reg_no: str


class DocDeclareIn(BaseModel):
    doc_type: str


class EstimateIn(BaseModel):
    lines: list[EstimateLine] = Field(default_factory=list)


class OpsStatusIn(BaseModel):
    status: str
    note: str | None = None
    approved_amount_inr: int | None = None


class IntakeUpdateIn(BaseModel):
    ops_state: str
    ops_note: str | None = None


class MessageIn(BaseModel):
    body: str


class CustomerDecisionIn(BaseModel):
    choice: Literal["PROCEED", "KEEP_BONUS"]


class RenewalReminderIn(BaseModel):
    opt_in: bool = True
