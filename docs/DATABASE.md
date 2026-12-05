# Database

**Local:** SQLite file `data\propvera.db` (foreign keys on, WAL mode). **Cloud:** PostgreSQL via `DATABASE_URL` (`postgres://` URLs are normalised to the psycopg3 driver). The same models and the same Alembic migration run on both; the full test suite was run against both (see TESTING.md).

## Tables (19)
| Table | Purpose |
|---|---|
| organizations, organization_settings | tenant of the SaaS; approval threshold, time zone, due-date targets |
| users, memberships | people and their role per organization (a person can belong to several); notification preferences |
| invitations | single-use invite links (only the token hash is stored; link is shown once, never emailed) |
| properties, units, tenants | the directory; archived instead of deleted |
| vendors, vendor_trades | contractors and their trades |
| maintenance_requests, request_events | requests (12 statuses) and their timeline (status changes, notes, AI runs, reviews) |
| work_orders, work_order_events | jobs, vendor, estimate/actual cost, schedule, verification |
| approvals | spend approvals with payload, requester, decider, note |
| attachments | file metadata (files live in `data\uploads`); soft-deleted |
| communications | message drafts and their approval/delivery state |
| notifications | in-app inbox with de-duplication keys |
| activity_logs | audit trail: who, what, when, from which IP |

Every business table has `org_id` and indexes on the columns used for filtering. CHECK constraints enforce valid statuses, priorities, categories and non-negative costs at the database level. Timestamps are stored in UTC.

## Migrations
`backend/alembic/versions/0001_baseline_schema.py`. Alembic runs automatically at startup. To add a change: edit `models.py`, then `alembic revision --autogenerate -m "describe"` from `backend/`, review the file, commit it. The drift test fails if you forget.

## Version 1 databases
Version 1 created tables without migrations. v2 detects this and stops with a clear message: v1 held demo data only, so delete `data\propvera.db` and start again.

## Backup
Stop Propvera, copy the whole `data\` folder. (Uploaded files are in `data\uploads`.) For PostgreSQL use your provider's backups or `pg_dump`.

## leads (migration 0002)
Platform-level demo requests: id, name, email (lower-case), company, job_title, property_count, message, message_hash (sha256, for repeat detection), status (new, contacted, qualified, closed), internal_notes, created_at, updated_at. No org_id, no IP or user agent. Migration `0002_leads.py` was tested upgrade, downgrade and upgrade again on a copy of a 0001 database with data; existing rows were untouched.

## P2 migrations (0004 to 0007)
- **0004** `membership_properties` (membership_id, property_id, unique pair; cascades on membership delete) and `invitations.property_ids`.
- **0005** work order evidence: `completion_report`, `completed_by_id`, `info_requested_at`, `info_request_note`, `reopen_count`, `verification_snapshot`; `work_order_events.kind`; `organization_settings.verification_policy`.
- **0006** `sla_alerts` and `organization_settings.sla_policy`.
- **0007** `recurring_reviews`.
Tested up, down to 0003 and up again on copies of seeded databases, on SQLite and PostgreSQL 16. SQLite migrations run with foreign keys off and a
foreign key check afterwards (`alembic/env.py`). Back up `data/` before upgrading.
- **0008** `knowledge_documents` (org_id, optional property_id, title, filename, type, size, chunk_count, uploader, soft-delete) and `knowledge_chunks` (document_id cascade, ordinal, text). Tested up, down and up on a seeded SQLite copy and on PostgreSQL 16.
- **0009** `knowledge_chunks.page`, `.embedding` (JSON), `.embedding_model`; `knowledge_documents.page_count`, `.extraction_note`, `.resident_visible`.
- **0010** `resident_invites`, `resident_accounts` (one per tenant, unique email), `resident_reports` (unit copied from the tenant record at submission).
Tested up, down and up on a seeded SQLite copy (data and foreign keys intact) and up/down/up on an empty PostgreSQL 16 database; the full test suite also ran on PostgreSQL.
