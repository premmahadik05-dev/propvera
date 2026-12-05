# Operational intelligence (P2)

Everything here is computed from your own requests, work orders and timestamps by rules you can read. **No AI model is used by any
P2 feature**, so all of it works without an API key. There are no scores, predictions or invented figures: where there is too
little data a screen says so.

## 1. Evidence-based completion and human verification
- A work order marked **completed** is not **verified**. A person with the verify permission (Owner, Administrator, Property Manager) decides.
- **Completion report** (who did the work, what was done, parts, hours, is it resolved, follow-up needed) plus completion notes,
  actual cost, and photos or documents attached as *completion evidence*.
- **Evidence checks** (rules, not AI): notes of 20+ characters, structured report, a completion photo, actual cost recorded, and a
  verifier who is a different person from the one who recorded completion. Flags (not blockers): issue only partly resolved,
  follow-up needed, actual cost over 120% of estimate, no vendor recorded.
- **Verification policy** (Settings, Organization): the owner or administrator chooses which checks are *required*. All are off by
  default so existing work flows are unchanged. When a required check fails, approval is refused (409 `evidence_required`) unless the
  verifier types an **override reason** (10+ characters), which is audited and shown on the work order.
- **Decisions:** approve, send back (returns to in progress, reason required), request more information (stays completed, approval is
  blocked until the information is provided, the person who recorded completion is notified), and **reopen** a verified work order
  (reason required, the earlier verification stays in the history).
- **Original complaint comparison:** the complaint beside the completion text, listing words from the complaint that the completion
  text never mentions. It is a prompt to look, not a finding.
- **Timestamps and history:** completion, each information request, each decision and each reopening are events with who and when;
  the checks as the verifier saw them are stored. Audit actions: `workorder.report_submitted`, `.info_requested`, `.info_provided`,
  `.verified`, `.verification_rejected`, `.reopened`.
- Pages: **Verification** (queue with tabs, filters, policy banner) and the work order page panels.

## 2. SLA and delay intelligence
- **Policy** (Settings, Service levels): hours allowed for review, vendor assignment, work start, inactivity and verification, by
  priority where it matters, and the warning percentage. Resolution due dates still come from "due hours" in organization settings.
- **Scan** (`sla.scan`) runs when the Attention page loads (at most once a minute) or on demand. It opens an alert when a rule is
  broken, updates it while it stays broken, and resolves it when the condition clears. Alert history is kept.
- **Kinds:** overdue, due soon, stalled (no activity of any kind), not reviewed, no vendor assigned, vendor has not started (or the
  scheduled visit time passed), waiting for verification.
- **Severity:** critical = emergency overdue/stalled/unassigned/not started; high priority overdue 24h+; anything overdue 72h+.
  Warning = other overdue, stalled, unassigned, not started, or unreviewed for twice the allowed time. Notice = due soon, unreviewed, waiting for verification.
- **Order of the attention list:** severity, then request priority, then how late. It is a sort, not a score.
- Each alert stores the **measurements** that triggered it, a **suggested next step**, and who to escalate to. Nothing is sent or
  done automatically; critical alerts other than overdue create in-app notifications for permitted members.
- **Delayed vendors:** vendors tied to open delay alerts, plus the share of their last 90 days of jobs finished after the due date
  (shown only with 3 or more jobs). **On-time completion rate** needs 5 or more resolved requests with a due date.

## 3. Recurring issues
Rules over requests with a category set by a person (default look-back 180 days):
- *Repeated in one unit*: 2+ requests for one category (weak), 3+ (moderate), or the same category again within 30 days after an
  earlier one was resolved (strong).
- *Reopened work*: a verified work order was reopened (strong).
- *Building-level*: 3+ requests for a category from 2+ units of one property in 60 days (moderate), with the words they share.
- *Category trend*: 3+ in the last 30 days and at least double the previous 30 days.
- *Vendor-related*: 2+ repeat or reopened cases after the same vendor's work. It is stated as an association, not as a finding about quality.
- *Equipment mentioned in text*: the same equipment named in 2+ requests for a unit. Propvera has **no asset records**, so this is text-based and labelled so.
Every pattern lists its supporting requests and the rule that fired, and carries the caveat that it is **not a diagnosis**.
A person can mark a pattern reviewed, action planned or dismissed (with a note). It stays hidden until new matching requests arrive. Audited.

## 4. Operational analytics
Filters: period (30 days to 12 months), property, category, priority, vendor. Sections: volume (created and resolved per week or
month, with a table), open backlog by age, resolution time (median and mean with the record count; withheld under 3 records),
on-time completion, categories with the previous period, vendor workload, verification status, property-level numbers and
trend, and cost where recorded (with how many jobs have a cost; jobs without a cost are never estimated). CSV export for volume,
categories, vendors, properties and cost (needs the export permission, audited). A "data quality" line counts requests without a
category or due date.

## 5. Property health
A summary per property of **named factors**, each with its numbers, the rule that sets its status, the records behind it, and
recommended actions: backlog, overdue work, SLA performance (90 days), repeated issues, equipment history (from request text),
vendor performance at that property, and verification backlog. **Inspection records** are listed as *not assessed* because Propvera
has none. The attention level is the worst factor that could be assessed (action needed, watch, no concerns, not enough data). It is
not a number and not a prediction of failures.

## Limits
- Rules and thresholds are defaults chosen for clarity, not validated against outcomes in your portfolio. Adjust the SLA policy to your operation.
- Counts are small on a new organization; the screens withhold medians and rates until there is enough data.
- Analytics loads up to 20,000 requests per view; narrow the filters beyond that.
- No background scheduler: scans run when someone opens the page or the notification bell.
