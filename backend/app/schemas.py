from pydantic import BaseModel, Field


class Declarations(BaseModel):
    driver_had_valid_licence: bool = True
    alcohol_involved: bool = False
    commercial_use: bool = False
    cause: str = "collision"


class EstimateLine(BaseModel):
    item: str = ""
    part_type: str
    amount_inr: int


class CustomGarage(BaseModel):
    name: str = ""
    address: str | None = None
    phone: str | None = None


class PreviewIn(BaseModel):
    claim_type: str
    incident_date: str
    reported_at: str | None = None
    garage_id: str | None = None
    custom_garage: CustomGarage | None = None
    description: str = ""
    declarations: Declarations = Field(default_factory=Declarations)
    documents_submitted: list[str] = Field(default_factory=list)
    estimate: list[EstimateLine] = Field(default_factory=list)


class FileClaimIn(PreviewIn):
    pass


class ContractClaimIn(PreviewIn):
    claim_id: str
    policy_no: str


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


class RenewalReminderIn(BaseModel):
    opt_in: bool = True
