# Phase 3 — capture, measurement evidence and AI

Desktop: http://127.0.0.1:8767/phone  
Protected key setup: http://127.0.0.1:8768/  
Phone: the hosted phone page, using the existing inventory dashboard sign-in

Run `start.ps1` to start the workspace. See `IPHONE-CHECK.md` for the one-time phone connection. No printer connection exists.

## Architecture and operating decisions

- Adds tables to the existing SQLite design store. Original recordings, chunks, frames, audio, transcripts, aligned observations, and provider receipts use the existing hash-verified immutable asset store. Existing backup machinery includes all registered assets and all SQLite tables.
- Uploads bind to project and design version at their start. Browser IndexedDB retains unfinished uploads; chunks are idempotent and resumable. Only complete hash-checked assembly earns a saved acknowledgement. Undo detaches evidence while retaining the original.
- Videos: at most 100 MB and 180 seconds; maximum six 640-pixel frames. Speech uses a 16 kHz mono derivative. Temporal alignment identifies the nearest sampled frame; it is not a claim that the spoken measurement identifies a particular face. Physical association requires owner confirmation.
- Manual typed and spoken observations outrank estimates. Conflicting observations block CAD work. Resolution retains every original observation and the chosen value. Any new observation invalidates the previous resolution. Measurement changes invalidate outstanding proposals.
- Automatic manufacturer lookup is bounded and cached for seven days for the current DCB115 workflow. No published dimensions are treated as fit measurements. Network failures lead to targeted measurement guidance; Skip remains available. Other product-family identity handling belongs with Phase 4.
- Local deterministic commands remain available. Live AI checks account model availability and selects Luna/Terra for extraction, Sol for ordinary design, and one Astra analysis after two recorded geometry failures for an exact version. Unknown provider/network outcomes never automatically retry. Successful identical design requests reuse their prior work record.
- AI emits only bounded structured data, never executable scripts or owner approvals. Relevant saved standards and measurements are loaded for each design call. The existing editable CAD worker, face/region mapping, checks, ghost preview, approval and production gates remain authoritative.

## Costs and secrets

The application admission limit is **$20 USD per America/Chicago calendar month**. The independent local ledger uses durable SQLite transactions. Each request reserves a conservative maximum before dispatch, including output tokens and normalized image inputs, a cache-write allowance and a 20% safety allowance. Actual token usage is reconciled conservatively; audio retains its rounded-duration amount. UI navigation, geometry selection and deterministic checks incur no API charges.

At 75% and 90%, the dashboard warns. Reservations with an unknown outcome remain held, including across month boundaries. A missing spending ledger creates a full-budget recovery hold; restoring old design work cannot create fresh spending allowance. This controls calls from this application, not other uses of the API account. The 20% allowance is conservative headroom, not an assertion of the user's tax rate or a guarantee about the provider's final invoice.

Prices were checked September 16, 2026 and must be reverified before October 17. Paid web tools are disabled because their retrieved-token maximum is not sufficiently bounded; manufacturer lookup uses ordinary bounded HTTPS requests. No API auto-reload or billing account setting is changed by the application.

API key and TLS private key use Windows DPAPI outside design storage and backups. The API key is never sent to the phone or returned by an endpoint. The September 20 hosted phone entry point uses inventory-backed credentials authentication, a NextAuth JWT browser session, same-origin request verification and an outbound home bridge. The earlier LAN pairing transport is disabled when cloud configuration is present. The local CA is constrained to this PC address and localhost; its signing key is discarded. The HTTP bootstrap serves only the public certificate. A Windows administrator must approve the narrowly scoped firewall rule. Remote access away from home is not configured.

Official references: [pricing](https://developers.openai.com/api/docs/pricing), [Whisper pricing and modalities](https://developers.openai.com/api/docs/models/whisper-1), [speech-to-text](https://developers.openai.com/api/docs/guides/speech-to-text), [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

## Validation

Use the project's `work/.venv/Scripts/python.exe` to run `test_phase3.py`, `test_integration.py`, and `prove_geometry.py`. These use isolated synthetic fixtures, preserve owner data, and do not make paid provider calls. The geometry proof uses the real editable CAD worker. A real provider and iPhone check must be documented separately; test fixtures do not substitute for either.

## Historical local phone access (September 18; superseded September 20)

Phone sign-in now persists across server and PC restarts. Each successful use renews a 30-day inactivity window (durable renewal at most hourly). The browser receives a Secure, HttpOnly, SameSite=Strict cookie; only its SHA-256 identifier and CSRF secret are retained in a Windows-DPAPI-encrypted, atomically replaced file outside project backups. Desktop Connect iPhone → Forget saved phones revokes all browsers. Missing/corrupt device storage fails closed. Clearing Safari website data, 30 days of inactivity, explicit revocation, or replacement of the Windows account requires pairing again. The first upgrade from the old memory-only sessions also requires one final pairing.

This matches the inventory dashboard’s remembered-browser behavior while retaining this specification’s home-computer service. It does not deploy Design Studio to Vercel or change the existing six-month local certificate lifetime. Seven new tests prove actual process-restart recovery, renewal, expiry, revocation, corruption handling, interrupted-write recovery and protected cookie/storage behavior; all 35 Phase 3 automated tests pass.

## Hosted phone access — current

See `CLOUD-ACCESS-REPORT.md` for architecture, deployment, tests and limitations. `cloud/` is a separate Vercel project; do not deploy to either inventory project. The live home bridge configuration is DPAPI-protected outside design backups. `start.ps1` starts the home service and outbound bridge; a per-user Windows Startup entry invokes it on sign-in. Changes to the phone/model frontend must be copied into the hosted assets and deployed as well as tested locally.
