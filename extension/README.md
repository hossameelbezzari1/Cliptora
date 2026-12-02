# CLIPTORA Browser Agent

The Browser Agent is a Manifest V3 execution endpoint for CLIPTORA's backend
workflow engine. It accepts only the versioned, allowlisted browser-command
protocol, executes commands in the user's existing Chrome/Edge profile, and
returns correlated structured results. Business decisions, selectors, loops,
conditions, account choices, and AI planning belong in the Python backend.

It never exports passwords, cookies, local/session storage, or pairing secrets,
and it does not accept JavaScript, Python, shell, DevTools, or remote code.

## Local installation

1. Start CLIPTORA's FastAPI backend and Vite frontend.
2. Open `chrome://extensions` (or `edge://extensions`).
3. Enable **Developer mode**, choose **Load unpacked**, and select this
   `extension` directory.
4. Open the authenticated CLIPTORA application. The page detects the stable
   extension ID, requests a one-time authorization ticket, and authorizes the
   extension automatically. The extension discovers the local backend and
   reconnects after Chrome or the backend restarts.

The popup is optional. It provides status, pause/cancel controls, and a manual
pairing fallback for recovery; ordinary setup does not require opening it.

## Protocol and safety

- Protocol `2.0` negotiates capabilities and supports individual commands,
  sequential batches, acknowledgement, progress, cancellation, timeout,
  duplicate detection, and unacknowledged-result replay.
- The backend attaches an HTTPS host allowlist to every command. The extension
  enforces it again before navigation, scripting, downloads, or tab inspection.
- Commands and parameters are validated against matching backend/extension
  schemas. Unsupported operations return `unsupported_operation`; file inputs,
  security challenges, and manual account actions return `awaiting_user_action`.
- A disconnect never automatically retries an ambiguous mutation such as a
  click. The backend requires state reconciliation first. Read-only commands
  may be replayed.
- HMAC WebSocket authentication uses a timestamp and one-time nonce. Automatic
  authorization tickets are short-lived, one-use, and bound to the page origin,
  page nonce, installation ID, and stable extension ID.

The legacy platform job adapters remain available only for existing workflow
compatibility while their backend command sequences are migrated and verified.
They are not used by the new `browser.extension` provider.
