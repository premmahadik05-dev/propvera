# Roadmap (suggested, not committed)

Follow your own rule first: **Gate A, 10 customer interviews, 5 with the same problem, 1 verbal pilot, before anything is launched to real customers.** This build is a demonstration tool for those conversations.

1. Run Windows scripts for real; fix what breaks. Verify live AI with a key and a handful of fictional requests.
2. From interviews: decide which of the five roles and which statuses real managers actually use; cut the rest.
3. Before any real data: password reset by email, 2FA for admins, external security review, backup/restore drill, error monitoring, privacy notice/terms reviewed by a lawyer, hosting decision (Vercel + managed Postgres + object storage).
4. Integrations alongside existing PM software (import properties/units/tenants first), tenant-facing intake (email/SMS/web form).
5. Background jobs (overdue reminders, email notifications), shared rate limiting, audit-log export, per-organization branding.

## After P1 (not built, not in the UI)
- Photo and audio understanding (needs a provider that supports images/audio, evidence labelling: observed / inferred / uncertain)
- Vendor ratings and feedback capture (then vendor matching can use them)
- Resident self-service intake with duplicate warnings
- Predictive maintenance and operational learning (needs months of real history)
- Next: OCR for scanned PDFs, resident password reset and email verification, resident photo upload, vendor ratings, SQL aggregates for heavy views, external security review.
- Done in P2: per-property access restrictions (see PROPERTY_ACCESS.md). Still to do: a property-scoped Copilot and per-property audit views
- Live AI quality evaluation set, once a key is available
