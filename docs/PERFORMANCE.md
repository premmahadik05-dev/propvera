# Performance review

**Measured** on one Linux machine with SQLite, the app in-process and synthetic data: 20 properties, 1,000 units, 10,000 requests and 4,000 work orders (no concurrency, no network).

| Endpoint | Time |
|---|---|
| Requests list (page of 50) | 0.07 s |
| Work orders list (page of 50) | 0.03 s |
| Dashboard | 0.63 s |
| Analytics (12 months) | 0.41 s |
| Recurring issues | 1.33 s |
| Potential risks | 1.12 s |
| Property health | 1.07 s |
| Attention page, first load (includes a scan) | 3.2 s |
| Attention page afterwards (scan fresh for 60 s) | 0.5 s |
| Maintenance memory for one request | 0.25 s |
| Cost reference for one request | 0.15 s |

- Lists are paginated on the server. Reports and analytics cap at 20,000 rows; recurring, risks and memory read at most 5,000 recent requests.
- Several intelligence views load rows and compute in Python (SLA compliance, recurring, health, BM25 search over up to 20,000 passages). That is fine at this size and will slow down with
  tens of thousands of open requests. Moving them to SQL aggregates or a background job is on the roadmap.
- The SLA scan runs on page load, not on a schedule. Not measured: PostgreSQL timing, concurrent users, browsers on slow devices.
