"""Server-side RBAC catalogue. Roles claimed by clients are never trusted."""

PERMISSIONS: dict[str, str] = {
    "dashboard:read": "View dashboard summary",
    "asset:create": "Upload image assets",
    "asset:read": "Read image assets and content",
    "analysis:create": "Create image analyses",
    "analysis:read": "Read image analyses",
    "analysis:update": "Update analysis notes and linkage",
    "ai:run": "Request advisory AI assessments",
    "ai:read_raw": "Read raw AI provider responses",
    "reference:create": "Add reference images",
    "reference:read": "Read reference images",
    "reference:update": "Update reference images",
    "reference:delete": "Archive reference images",
    "screening:run": "Run screening against the reference collection",
    "match:read": "Read screening matches",
    "review:read": "Read review queue and history",
    "review:create": "Record review decisions",
    "review:override": "Override a prior review decision",
    "review:escalate": "Escalate matches",
    "case:read": "Read cases",
    "case:create": "Create cases",
    "case:update": "Update cases",
    "case:note": "Add case notes",
    "case:evidence": "Attach case evidence",
    "audit:read": "Read audit trail",
    "security:read": "Read security events",
    "security:acknowledge": "Acknowledge security events",
    "settings:read": "Read settings",
    "settings:write": "Change settings",
    "user:read": "Read users",
    "user:manage": "Manage users and role assignments",
    "report:read": "Generate reports",
    "sync:use": "Use offline sync",
}

_VIEWER = {"dashboard:read", "asset:read", "analysis:read", "reference:read", "match:read", "review:read",
           "case:read", "report:read"}
_REVIEWER = _VIEWER | {"asset:create", "analysis:create", "analysis:update", "screening:run", "review:create",
                       "case:note", "ai:run", "sync:use"}
_SENIOR = _REVIEWER | {"review:override", "review:escalate", "reference:create", "reference:update",
                       "ai:read_raw", "case:evidence"}
_INVESTIGATOR = _VIEWER | {"asset:create", "analysis:create", "analysis:update", "screening:run", "review:escalate",
                           "case:create", "case:update", "case:note", "case:evidence", "ai:run", "sync:use",
                           "audit:read"}

ROLE_DEFINITIONS: dict[str, dict] = {
    "viewer": {"name": "Viewer", "description": "Read-only access", "permissions": _VIEWER},
    "reviewer": {"name": "Reviewer", "description": "Screens images and records review decisions",
                 "permissions": _REVIEWER},
    "senior_reviewer": {"name": "Senior Reviewer", "description": "Overrides, escalations and reference curation",
                        "permissions": _SENIOR},
    "investigator": {"name": "Investigator", "description": "Manages cases and evidence",
                     "permissions": _INVESTIGATOR},
    "administrator": {"name": "Administrator", "description": "Full administrative access",
                      "permissions": set(PERMISSIONS)},
}
