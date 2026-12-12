import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
VAR_DIR = ROOT / "backend" / "var"
UPLOAD_DIR = VAR_DIR / "uploads"
POLICY_DB = VAR_DIR / "valid_policies.db"
CLAIMS_DB = VAR_DIR / "current_claims.db"

SECRET = os.environ.get("CLAIMDESK_SECRET", "claimdesk-dev-secret-change-me")
OPS_KEY = os.environ.get("OPS_KEY", "ops-demo")
TOKEN_TTL_HOURS = 24

ENGINE_VERSION = "phase1-1.0"
DEDUCTIBLE_INR = 1000

CLAIM_TYPES = ["accident", "theft", "flood", "glass"]
PART_TYPES = ["plastic", "rubber", "fibreglass", "glass", "paint", "labour", "metal", "total"]

REQUIRED_DOCUMENTS = {
    "accident": ["RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "PHOTOS"],
    "theft": ["RC", "DRIVING_LICENCE", "FIR", "BOTH_KEYS"],
    "flood": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
    "glass": ["RC", "PHOTOS", "REPAIR_ESTIMATE"],
}

APPROVED_STATUSES = ("FAST_TRACK_APPROVED", "APPROVED", "SETTLED")

STATUSES = [
    "SUBMITTED",
    "DOCS_PENDING",
    "MANUAL_REVIEW",
    "SENIOR_REVIEW",
    "CUSTOMER_CONFIRMATION_PENDING",
    "FAST_TRACK_APPROVED",
    "APPROVED",
    "REJECT_RECOMMENDED",
    "REJECTED",
    "SETTLED",
    "AUTO_CLOSED",
    "WITHDRAWN",
]

ALLOWED_TRANSITIONS = {
    "SUBMITTED": ["DOCS_PENDING", "MANUAL_REVIEW", "SENIOR_REVIEW", "FAST_TRACK_APPROVED", "APPROVED", "REJECT_RECOMMENDED", "REJECTED", "WITHDRAWN"],
    "DOCS_PENDING": ["SUBMITTED", "MANUAL_REVIEW", "REJECT_RECOMMENDED", "REJECTED", "AUTO_CLOSED"],
    "MANUAL_REVIEW": ["SUBMITTED", "SENIOR_REVIEW", "FAST_TRACK_APPROVED", "APPROVED", "REJECT_RECOMMENDED", "REJECTED", "SETTLED", "WITHDRAWN"],
    "SENIOR_REVIEW": ["MANUAL_REVIEW", "APPROVED", "REJECT_RECOMMENDED", "REJECTED", "SETTLED"],
    "CUSTOMER_CONFIRMATION_PENDING": ["SUBMITTED", "MANUAL_REVIEW", "APPROVED", "REJECTED", "AUTO_CLOSED"],
    "FAST_TRACK_APPROVED": ["SETTLED", "REJECTED", "WITHDRAWN"],
    "APPROVED": ["SETTLED", "WITHDRAWN"],
    "REJECT_RECOMMENDED": ["MANUAL_REVIEW", "SENIOR_REVIEW", "APPROVED", "REJECTED"],
    "REJECTED": [],
    "SETTLED": [],
    "AUTO_CLOSED": [],
    "WITHDRAWN": [],
}

TERMINAL_STATUSES = {"REJECTED", "SETTLED", "AUTO_CLOSED", "WITHDRAWN"}

# Customer-initiated only. Ops status updates must never set these.
WITHDRAWABLE_STATUSES = {
    "SUBMITTED",
    "MANUAL_REVIEW",
    "CUSTOMER_CONFIRMATION_PENDING",
    "FAST_TRACK_APPROVED",
    "APPROVED",
}

STATUS_LABELS = {
    "SUBMITTED": "Submitted",
    "DOCS_PENDING": "Documents needed",
    "MANUAL_REVIEW": "In review",
    "SENIOR_REVIEW": "Senior review",
    "CUSTOMER_CONFIRMATION_PENDING": "Your decision",
    "FAST_TRACK_APPROVED": "Approved",
    "APPROVED": "Approved",
    "REJECT_RECOMMENDED": "Under review",
    "REJECTED": "Rejected",
    "SETTLED": "Settled",
    "AUTO_CLOSED": "Closed",
    "WITHDRAWN": "Withdrawn",
}

DOC_LABELS = {
    "RC": "Registration certificate (RC)",
    "DRIVING_LICENCE": "Driving licence",
    "REPAIR_ESTIMATE": "Repair estimate",
    "PHOTOS": "Photos of the damage",
    "FIR": "Police FIR",
    "BOTH_KEYS": "Both car keys",
}

CLAIM_TYPE_LABELS = {
    "accident": "Accident or collision",
    "theft": "Theft",
    "flood": "Flood or water damage",
    "glass": "Glass or windshield",
}

CAUSE_OPTIONS = [
    "collision",
    "theft",
    "fire",
    "flood",
    "natural_calamity",
    "mechanical_breakdown",
    "electrical_breakdown",
    "wear_and_tear",
]
