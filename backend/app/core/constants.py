ADVISORY_NOTICE = (
    "Advisory screening output only. Similarity is not identity. VoterGuard performs no facial "
    "recognition, identifies no individuals, and makes no determination of fraud or misconduct. "
    "Human review is mandatory and all decisions rest with authorized reviewers."
)

AI_CONFIDENCE_SEMANTICS = (
    "Model-reported score for the technical assessment only. It is not a probability of identity, "
    "duplication, fraud or misconduct."
)

AI_STANDARD_LIMITATIONS = [
    "Advisory only; human review is mandatory.",
    "No facial recognition or identification of individuals is performed or implied.",
    "Similarity is not identity.",
    "No determination of fraud or electoral misconduct is made.",
]

REVIEW_DECISIONS = ("Confirmed Duplicate", "Not Duplicate", "Needs More Information", "Escalated")
OPEN_REVIEW_STATUSES = ("Pending", "Needs More Information")
CASE_STATUSES = ("Open", "Pending Review", "Escalated", "Resolved", "Closed")
CASE_PRIORITIES = ("Routine", "Elevated", "High", "Urgent")
EVIDENCE_TYPES = ("Image Analysis", "Match Pair", "Metadata Extract", "Reviewer Memo")
REFERENCE_STATUSES = ("Active", "Flagged for Review", "Archived")
ALL_JURISDICTIONS = "*"
