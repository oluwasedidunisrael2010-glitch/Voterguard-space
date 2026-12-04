-- VoterGuard initial SQLite schema (MVP baseline)
-- Run via Alembic migration in production; this file is a readable SQL reference.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS roles (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  description TEXT
);
CREATE TABLE IF NOT EXISTS permissions (
  code TEXT PRIMARY KEY,
  description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS role_permissions (
  role_id TEXT NOT NULL REFERENCES roles(id),
  permission_code TEXT NOT NULL REFERENCES permissions(code),
  PRIMARY KEY(role_id, permission_code)
);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  display_name TEXT NOT NULL,
  title TEXT,
  department TEXT,
  password_hash TEXT,
  external_subject TEXT UNIQUE,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_active_at TEXT
);
CREATE TABLE IF NOT EXISTS user_roles (
  user_id TEXT NOT NULL REFERENCES users(id),
  role_id TEXT NOT NULL REFERENCES roles(id),
  jurisdiction_scope TEXT,
  granted_by TEXT REFERENCES users(id),
  granted_at TEXT NOT NULL,
  PRIMARY KEY(user_id, role_id, jurisdiction_scope)
);
CREATE TABLE IF NOT EXISTS auth_sessions (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  refresh_token_hash TEXT NOT NULL UNIQUE,
  client_id TEXT,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  created_at TEXT NOT NULL,
  last_used_at TEXT
);
CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY,
  owner_user_id TEXT NOT NULL REFERENCES users(id),
  original_filename TEXT NOT NULL,
  storage_key TEXT NOT NULL UNIQUE,
  mime_type TEXT NOT NULL,
  file_size_bytes INTEGER NOT NULL CHECK(file_size_bytes > 0),
  sha256_hash TEXT NOT NULL CHECK(length(sha256_hash)=64),
  width INTEGER NOT NULL CHECK(width > 0),
  height INTEGER NOT NULL CHECK(height > 0),
  created_at TEXT NOT NULL,
  deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_assets_sha256 ON assets(sha256_hash);
CREATE TABLE IF NOT EXISTS analyses (
  id TEXT PRIMARY KEY,
  record_code TEXT NOT NULL UNIQUE,
  asset_id TEXT NOT NULL REFERENCES assets(id),
  case_id TEXT,
  reference_notes TEXT NOT NULL DEFAULT '',
  reviewer_notes TEXT NOT NULL DEFAULT '',
  perceptual_hash TEXT NOT NULL CHECK(length(perceptual_hash)=16),
  phash_algorithm TEXT NOT NULL DEFAULT 'dhash-64-v1',
  quality TEXT NOT NULL CHECK(quality IN ('High','Acceptable','Low Quality','Degraded')),
  metadata_availability TEXT NOT NULL,
  metadata_summary_json TEXT NOT NULL DEFAULT '{}',
  created_by TEXT NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  archived_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_analyses_created ON analyses(created_at DESC);
CREATE TABLE IF NOT EXISTS analysis_checks (
  id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL REFERENCES analyses(id),
  name TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('Pass','Advisory','Warning')),
  detail TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analysis_findings (
  id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL REFERENCES analyses(id),
  category TEXT NOT NULL,
  severity TEXT NOT NULL,
  summary TEXT NOT NULL,
  detail TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_assessments (
  id TEXT PRIMARY KEY,
  analysis_id TEXT NOT NULL REFERENCES analyses(id),
  provider TEXT NOT NULL,
  model_name TEXT NOT NULL,
  model_version TEXT NOT NULL,
  assessment TEXT NOT NULL,
  confidence REAL CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
  confidence_semantics TEXT NOT NULL,
  limitations_json TEXT NOT NULL,
  raw_result_json TEXT,
  input_sha256 TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','completed','unavailable','failed')),
  processing_time_ms INTEGER,
  assessed_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reference_images (
  id TEXT PRIMARY KEY,
  reference_code TEXT NOT NULL UNIQUE,
  asset_id TEXT NOT NULL REFERENCES assets(id),
  label TEXT NOT NULL,
  jurisdiction_code TEXT NOT NULL,
  perceptual_hash TEXT NOT NULL CHECK(length(perceptual_hash)=16),
  phash_algorithm TEXT NOT NULL DEFAULT 'dhash-64-v1',
  quality TEXT NOT NULL,
  metadata_availability TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('Active','Flagged for Review','Archived')),
  notes TEXT NOT NULL DEFAULT '',
  added_by TEXT NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  archived_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_reference_scope_status ON reference_images(jurisdiction_code,status);
CREATE TABLE IF NOT EXISTS matches (
  id TEXT PRIMARY KEY,
  match_code TEXT NOT NULL UNIQUE,
  analysis_id TEXT NOT NULL REFERENCES analyses(id),
  reference_image_id TEXT NOT NULL REFERENCES reference_images(id),
  match_type TEXT NOT NULL,
  similarity_score REAL NOT NULL CHECK(similarity_score >= 0 AND similarity_score <= 100),
  hamming_distance INTEGER NOT NULL CHECK(hamming_distance >= 0 AND hamming_distance <= 64),
  algorithm_version TEXT NOT NULL,
  screening_priority TEXT NOT NULL,
  review_status TEXT NOT NULL DEFAULT 'Pending',
  hash_findings TEXT NOT NULL DEFAULT '',
  metadata_findings TEXT NOT NULL DEFAULT '',
  ai_findings TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  UNIQUE(analysis_id, reference_image_id)
);
CREATE INDEX IF NOT EXISTS ix_matches_status ON matches(review_status,created_at DESC);
CREATE TABLE IF NOT EXISTS reviews (
  id TEXT PRIMARY KEY,
  match_id TEXT NOT NULL REFERENCES matches(id),
  reviewer_id TEXT NOT NULL REFERENCES users(id),
  decision TEXT NOT NULL CHECK(decision IN ('Confirmed Duplicate','Not Duplicate','Needs More Information','Escalated')),
  notes TEXT NOT NULL CHECK(length(trim(notes)) > 0),
  is_override INTEGER NOT NULL DEFAULT 0 CHECK(is_override IN (0,1)),
  supersedes_review_id TEXT REFERENCES reviews(id),
  created_at TEXT NOT NULL,
  match_version_at_decision INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reviews_match ON reviews(match_id,created_at);
CREATE TABLE IF NOT EXISTS cases (
  id TEXT PRIMARY KEY,
  case_number TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  jurisdiction TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('Open','Pending Review','Escalated','Resolved','Closed')),
  priority TEXT NOT NULL CHECK(priority IN ('Routine','Elevated','High','Urgent')),
  lead_investigator_id TEXT REFERENCES users(id),
  created_by TEXT NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  closed_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_cases_status_priority ON cases(status,priority,updated_at DESC);
CREATE TABLE IF NOT EXISTS case_analyses (
  case_id TEXT NOT NULL REFERENCES cases(id),
  analysis_id TEXT NOT NULL REFERENCES analyses(id),
  linked_by TEXT NOT NULL REFERENCES users(id),
  linked_at TEXT NOT NULL,
  PRIMARY KEY(case_id,analysis_id)
);
CREATE TABLE IF NOT EXISTS case_matches (
  case_id TEXT NOT NULL REFERENCES cases(id),
  match_id TEXT NOT NULL REFERENCES matches(id),
  linked_by TEXT NOT NULL REFERENCES users(id),
  linked_at TEXT NOT NULL,
  PRIMARY KEY(case_id,match_id)
);
CREATE TABLE IF NOT EXISTS case_notes (
  id TEXT PRIMARY KEY,
  case_id TEXT NOT NULL REFERENCES cases(id),
  author_id TEXT NOT NULL REFERENCES users(id),
  body TEXT NOT NULL CHECK(length(trim(body)) > 0),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_evidence (
  id TEXT PRIMARY KEY,
  case_id TEXT NOT NULL REFERENCES cases(id),
  evidence_type TEXT NOT NULL CHECK(evidence_type IN ('Image Analysis','Match Pair','Metadata Extract','Reviewer Memo')),
  reference_id TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  added_by TEXT NOT NULL REFERENCES users(id),
  added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_events (
  id TEXT PRIMARY KEY,
  case_id TEXT NOT NULL REFERENCES cases(id),
  actor_id TEXT NOT NULL REFERENCES users(id),
  event TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
  id TEXT PRIMARY KEY,
  request_id TEXT,
  actor_id TEXT REFERENCES users(id),
  actor_role_snapshot TEXT,
  category TEXT NOT NULL,
  action TEXT NOT NULL,
  target_type TEXT,
  target_id TEXT,
  case_id TEXT REFERENCES cases(id),
  status TEXT NOT NULL,
  detail_redacted TEXT NOT NULL DEFAULT '',
  client_id TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_events(created_at DESC);
CREATE INDEX IF NOT EXISTS ix_audit_actor ON audit_events(actor_id,created_at DESC);
CREATE TABLE IF NOT EXISTS security_events (
  id TEXT PRIMARY KEY,
  actor_id TEXT REFERENCES users(id),
  event_type TEXT NOT NULL,
  severity TEXT NOT NULL CHECK(severity IN ('Info','Warning','Critical')),
  source TEXT NOT NULL,
  message_redacted TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS security_event_acknowledgements (
  id TEXT PRIMARY KEY,
  security_event_id TEXT NOT NULL REFERENCES security_events(id),
  acknowledged_by TEXT NOT NULL REFERENCES users(id),
  notes TEXT NOT NULL DEFAULT '',
  acknowledged_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_devices (
  client_id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  device_label TEXT,
  last_seen_at TEXT NOT NULL,
  last_pulled_cursor TEXT,
  is_revoked INTEGER NOT NULL DEFAULT 0 CHECK(is_revoked IN (0,1))
);
CREATE TABLE IF NOT EXISTS sync_operation_receipts (
  id TEXT PRIMARY KEY,
  client_id TEXT NOT NULL REFERENCES sync_devices(client_id),
  idempotency_key TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  action TEXT NOT NULL,
  status TEXT NOT NULL,
  response_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(client_id,idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_sync_receipts_status ON sync_operation_receipts(status,created_at);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  scope_type TEXT NOT NULL DEFAULT 'system',
  scope_id TEXT,
  updated_by TEXT REFERENCES users(id),
  updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1
);
