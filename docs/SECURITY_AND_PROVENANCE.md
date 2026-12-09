# Security, Data Provenance & Model Limitations

## 1. Non-Negotiable Decision-Support Guardrails

- **No autonomous dispatch:** Team assignment proposals and approvals record human coordination intent only; the API provides no automated dispatch endpoint.
- **No unapproved external alerts:** Alerts follow `draft -> approved -> confirmed send`. Sending requires `approver` role, matching immutable `message_hash`, unique `idempotency_key`, `confirm_send=true`, and `confirmation_phrase="CONFIRM SEND"`. Default `ALERT_PROVIDER=mock` writes to `alert_deliveries` in-app only.
- **No route safety guarantees:** Route recommendations explicitly attach caveats requiring local human verification and never assert physical passability or safety.

## 2. Authentication, RBAC & Data Protection

- **Roles:** `viewer`, `analyst`, `coordinator`, `approver`, `admin` enforced server-side on every mutating and restricted endpoint.
- **Restricted fields:** Team `contact_ref` is masked as `[RESTRICTED]` for `viewer` and `analyst` roles.
- **Uploads:** Validated for extension (`.geojson`, `.json`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`), MIME type, size limit (`MAX_UPLOAD_BYTES`), magic-byte headers, filename sanitization, SHA-256 checksum, and stored outside the web root.
- **Audit trail:** Append-only `audit_log` records consequential actions (event changes, boundary reviews, priority overrides, saved plans, inventory adjustments, assignment approvals, alert approvals/sends/cancellations) with automatic credential/contact redaction.
- **Retention:** Store uploaded imagery and personal contact references only for the active incident retention window defined by the operating agency; purge `UPLOAD_DIR` artifacts when events are decommissioned.

## 3. Model & Data Assumptions / Limitations

- **Demo fixtures:** All seeded data (`Demo Kalindi Basin Flood`) are explicitly fictional and labelled `data_mode: "demo"`.
- **Flood segmentation:** PyTorch U-Net preprocessing specification (`EPSG:4326`, `512x512` tiles, `[R,G,B,NIR]`) is implemented, but no trained weights ship in the repository (`not_configured` by default; explicit labelled `demo` fixture available for demos).
- **Damage detection:** Uses paired, georeferenced pre/post RGB GeoTIFFs and a verified TorchScript xBD model with a labelled held-out evaluation manifest. Outputs are proposed observations requiring analyst review. No dataset or weights ship in the repository, so the capability remains `not_configured` until the optional runtime and trusted artifacts are supplied.
- **Risk prediction:** Uses `risk-baseline-v1` (deterministic weighted heuristic); XGBoost/LSTM remain gated until temporal training data and held-out evaluations exist.
- **Priority scoring (`priority-v1`):** Weighted sum (`0.35` population exposure, `0.30` severity, `0.20` critical facilities, `0.15` access isolation) renormalized strictly over known components. Zero known components yields `status: "unscored"` (never zero).
- **Cost optimisation:** OR-Tools CBC solver (or `greedy_baseline`) assumes straight-line geodesic transport cost per km per unit and does not model road closures or vehicle routing constraints.
