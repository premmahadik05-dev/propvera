# AI guide

## What AI does here
1. **Classify a request** (button on the request page): category, suggested priority with reasoning, recommended trade, safety/emergency flag, details found (each marked *confirmed* = stated in the text, or *inferred*), missing information, follow-up questions to ask the tenant, uncertain classifications and a confidence level.
2. **Draft a message** to a tenant or vendor (optional checkbox on "Draft message"). Always a draft a person edits and approves.
3. **Summarise maintenance history** of a property or unit (falls back to a plain computed count when AI is off).

## What AI never does
- It never sets the final category/priority, approves spend, assigns a vendor, sends a message or closes a request. It does not change a request on its own (an automated test checks this).
- It does not see tenant names, phone numbers or emails (an automated test checks the outgoing request body). It sees the request text and the property city/unit label.
- It is not presented as a professional inspection or safety diagnosis; the panel says so.

## Turning it on
1. Create an API key in the Anthropic Console (console.anthropic.com) and set a monthly spend limit there.
2. Open \`.env\` in the Propvera folder, set \`ANTHROPIC_API_KEY=...\`, save.
3. Run STOP_PROPVERA.bat, then START_PROPVERA.bat. Settings > "AI and email" shows "Configured".
The key stays on your computer in \`.env\`; it is never sent to the browser or shown in any response. Default model: \`claude-opus-5-5\` (change with \`PROPVERA_AI_MODEL\`). Cost is pay-as-you-go; one classification is one short request.

## When it is not configured or fails
The app says "AI is not configured" and disables the button; everything can be done by hand. Failures are shown with a reason and recorded on the request: bad key, no permission, unknown model, rate limit, timeout, connection problem, refusal, truncated or unreadable output. A failed run changes nothing and can be retried.

## Honest status of verification
The Anthropic request/response path is tested against a **local fake HTTP server** (success, refusal, bad key, rate limit, server error, unknown model, truncated, malformed output, timeout, privacy of the outgoing body). **It has not been run against the live Anthropic service**, because no API key was available while building. Expect to verify the first real run yourself and tell us what you see. \`PROPVERA_AI_PROVIDER=stub\` enables a keyword stub used by automated tests; everything it produces is labelled "TEST STUB, not real AI" and it is refused in production mode.

## Website live AI demo (optional, off by default)
The landing page has a "Try it with your own sample issue" box. It calls `POST /api/public/ai-demo`, which runs the same classifier as the app on one typed sample and stores nothing (no database access).
* Off unless `PROPVERA_PUBLIC_AI_DEMO=true` **and** an `ANTHROPIC_API_KEY` is set. Otherwise the box shows the server's honest reason and the textarea is disabled. Output is never fabricated.
* Anonymous visitors spend your API budget, so it is limited per IP (`PROPVERA_PUBLIC_AI_DEMO_PER_IP_PER_HOUR`, default 5) and in total (`..._TOTAL_PER_HOUR`, default 60).
* The result is labelled "Live AI result" (or "Test stub, not real AI" for the test provider). Tested only against a local fake Anthropic server (17 backend tests); not against the live service.
* The three pre-written examples above the box are labelled "Demo data".
