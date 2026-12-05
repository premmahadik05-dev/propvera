# Photo and voice intake, PDF knowledge, and meaning-based search: providers and honest status

**None of the provider-backed paths below has been run against a live provider in this build** (no keys were available). They were tested against local fake servers, which prove the request, validation, error handling and confirmation flow, and nothing about model quality.

## Photo intake (vision)
- Where: *Log a maintenance request* → "Start from a photo". Needs `ANTHROPIC_API_KEY`. JPG, PNG, GIF, WebP up to 5 MB (the Anthropic image limit; check current provider docs).
- Validation: extension and file contents must agree (magic bytes); PDFs and other types are refused; empty and oversized files are refused before anything is sent.
- What is sent: the image and "city, unit number". No tenant name, phone or email. The photo is **not stored** by this step; you can tick "Attach the photo" to save it as a normal attachment when you create the request.
- Output: a **draft** with *observed* and *inferred* lists kept apart, suggested category and priority, uncertainties and missing information. The form fields are filled for you to edit. **No request is created or changed until a person presses Log request.**
- Failures (no key, rejected key, rate limit, provider error, unreadable answer) are shown plainly; manual entry always works.

## Voice intake
- Anthropic's API (per its current documentation) takes images and PDFs but not audio, so voice needs a **separate speech provider**: `PROPVERA_SPEECH_PROVIDER=openai_compatible` with `PROPVERA_SPEECH_API_KEY`, `PROPVERA_SPEECH_BASE_URL`, `PROPVERA_SPEECH_MODEL` (any server implementing `POST /audio/transcriptions`).
- WAV, MP3, M4A, OGG, WebM, FLAC up to 10 MB, checked by content. Audio is not stored. The transcript is sent to the speech provider; the text is then turned into a draft by the Anthropic model. Without an Anthropic key the transcript is still shown with a keyword-rule draft, labelled as such.
- Same confirmation rule as photos.

## PDF knowledge upload
Text-based PDFs up to 5 MB and 300 pages, using `pypdf` 7.2.0 (BSD-3-Clause, pure Python). Checks: `%PDF-` header, MIME type, malformed or truncated files, password-protected files (refused), page limit.
Page numbers are kept and shown with each passage. **Scanned or image-only PDFs have no text: they are refused with an explicit message** (no OCR), and a PDF with some text-less pages is accepted with a visible note listing the pages that are not searchable.
Extraction can fail on unusual PDFs (odd fonts, columns merged in the wrong order); check important passages against the original. A very complex PDF can take a few seconds to read; there is no per-file time limit beyond the size and page limits.

## Meaning-based search
- Keyword (BM25) search always runs and is the fallback. If `PROPVERA_EMBEDDING_PROVIDER=openai_compatible` is set (key, base URL, model), new documents are embedded on upload and "Re-index" embeds older ones; results then merge keyword and meaning matches and say which found each passage.
- Access filters (organization, property, resident visibility) are applied in the database query **before** any scoring, for both keyword and meaning search.
- If the provider fails, search continues by keyword and says so. Vectors are stored in the database (JSON) and compared in Python; fine for thousands of passages, not for millions.
- The only embedding provider exercised in tests is a **test double** whose vectors are not semantic (it maps a few synonyms so plumbing can be tested). It is labelled "test double (not semantic)" wherever shown. Real semantic quality, the `PROPVERA_EMBEDDING_MIN_SIMILARITY` default of 0.30 and the cost of embedding your documents are **untested**. Sending documents to an embedding provider sends their text to that provider.

## Live check you can run
`cd backend` then `..\.venv\Scripts\python ..\scripts\live_ai_check.py` after putting your key in `.env`. It makes six small real calls (classification, draft, summary, Copilot routing, a vision request with a plain generated image, transcript extraction) and prints PASS, FAIL or NOT TESTED for each. Without a key it prints NOT TESTED and calls nothing. It cannot judge quality. Speech and embeddings are separate providers; test them by uploading a short recording and by re-indexing a document.
