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
  schemas. File inputs are selected through one fixed, internal DevTools
  operation after a signed CLIPTORA media download; workflows cannot submit
  arbitrary DevTools commands. Unsupported operations and security challenges
  return structured errors instead of simulated success.
- A disconnect never automatically retries an ambiguous mutation such as a
  click. The backend requires state reconciliation first. Read-only commands
  may be replayed.
- Cookie values are never returned to CLIPTORA. Cookie import, protected export,
  deletion, and clearing are local popup actions that require an optional Chrome
  permission and explicit user confirmation.
- Sessions own their tabs and windows, serialize commands, and survive service
  worker restarts. They are logical sessions in the current Chrome profile, not
  isolated browser profiles or independent cookie stores.
- HMAC WebSocket authentication uses a timestamp and one-time nonce. Automatic
  authorization tickets are short-lived, one-use, and bound to the page origin,
  page nonce, installation ID, and stable extension ID.

Browser Agent 2.2 contains no website URLs, selectors, or platform operations.
Existing provider workflows are translated by the CLIPTORA backend into the same
native command protocol; obsolete platform jobs are rejected explicitly.
