---
paths:
  - "api/**/*.py"
---

# API (api/**) rules (api/**/*.py)

- **Every response uses the `{ success, data, error }` envelope.** Success: `{"success": true, "data": {...}, "error": null}`. Failure: `{"success": false, "data": null, "error": {"code": "...", "message": "..."}}`. No bare dicts, no raw model returns from a route.
- **Pydantic v2 at every trust boundary.** Request bodies, query params, and external/ADK agent outputs are validated before use. Pydantic models are the single source of truth — the OpenAPI schema and the frontend TS types are generated from them, so a loose model is a loose contract everywhere.
- **`workspace_id` scoping is mandatory.** This is multi-tenant. Every query touching tenant-owned data filters on `workspace_id` taken from the authenticated request, never from the request body. A query without tenant scoping is a data-leak bug, not a style issue.
- **Google ADK agents live behind a service layer.** Routes call services; services call agents. No `google.adk` import inside a route handler. Agent calls are long-running — they belong in background jobs with a persisted status, not in a request/response cycle.
- **AI output is untrusted input.** Research results, clustered opportunities, and generated content get validated and persisted; they are never interpolated straight into a response or a query.
- Detailed conventions: load the `api-contracts` skill.
