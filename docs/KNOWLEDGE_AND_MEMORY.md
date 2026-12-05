# P3: maintenance memory, cost history, potential risks and knowledge search

None of these use a language model. They work without an API key and nothing here has been tested against a live AI provider.

## Maintenance memory (request page, "Similar past cases")
For an open request, Propvera searches resolved requests of the last two years the member is allowed to see. A case is shown when it shares
distinctive words with this request (25% overlap or more), or is in the same unit and category. For each case it shows why it matched,
the resolution notes, and each work order's vendor, completion notes, verification status and recorded cost. Vendors listed are those who did
the earlier work; this is **not** a recommendation. Tenant contact details are never included. Limits: it matches words, not meaning;
it cannot show that an earlier fix will work again.

## Cost history (request page, "Cost history")
For a request with a category set by a person, Propvera shows the minimum, median and maximum of **recorded actual costs** of completed work
orders in the same category, for all properties and for this property. A range appears only with 3 or more recorded costs. Work orders with
no recorded cost are left out and nothing is estimated for them. It is a reference to your own history, **not a quote or a prediction**; job size,
parts and access differ. Needs the work-order permission.

## Potential risks (page "Potential risks")
Fixed rules over the last 60 days: safety wording in a request not yet assigned for 4 hours; water-related wording repeated in one unit;
water-related wording across 3 or more units of a property in 30 days; critical SLA alerts still open. Every item is labelled a potential risk
with the records and a suggested action. Weather, building age, equipment condition and inspections are not recorded, so no rule uses them.
A request that no rule matches is not necessarily low risk.

## Knowledge documents and search (page "Knowledge")
- **Upload** `.pdf`, `.docx`, `.txt`, `.md` or `.csv` up to 5 MB (Owner, Administrator, Property Manager).
  Type and content are checked (UTF-8 text, a valid zip with `word/document.xml`, no binary), and the original file is not kept: only extracted text,
  split into passages of about 900 characters.
- **Search** ranks passages by BM25 keyword relevance and returns the passage text **verbatim** with document, file name and passage number.
  Nothing is generated or summarized, so nothing can be made up. **Meaning-based matching exists only when an embedding provider is configured** (not tested live); otherwise "furnace" will not find "heater".
- **Access:** documents belong to the organization or to one property. Search only reads the caller's organization. A member restricted to
  properties sees organization-wide documents and documents of their own properties; they can add documents for their own properties only and cannot add or remove organization-wide ones.
- **Audit:** upload, delete and search events are logged; the search question is **not** logged.
- **Prompt injection:** no model reads document text. It is stored and shown as plain text, so instructions inside a document are not followed. If a language model is ever
  added to this feature, retrieved passages must be passed as quoted data only.
- Do not upload passwords, keys or personal data. Anyone in the organization with access to the document can read it. Documents are stored in the database, not encrypted at rest.

## Added after this document was first written
PDF upload with page numbers, meaning-based search through an embedding provider (keyword fallback), the resident assistant and photo/voice intake now exist. See `INTAKE_AND_PROVIDERS.md` and `RESIDENT_PORTAL.md`. Still not built: OCR for scanned PDFs, generated (AI-written) answers over documents.
