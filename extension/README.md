# CLIPTORA Browser Bridge

The Browser Bridge is a Manifest V3 Chrome/Edge extension that executes an
allowlisted CLIPTORA job in the user's existing signed-in browser session. It
does not read or export passwords, cookies, local storage, or session storage,
and it does not accept arbitrary JavaScript from the backend.

## Install locally

1. Start CLIPTORA's FastAPI backend and Vite frontend.
2. Open `chrome://extensions` (or `edge://extensions`).
3. Enable **Developer mode**, choose **Load unpacked**, and select this
   `extension` directory.
4. In CLIPTORA, open **Settings & Connections → CLIPTORA Browser Bridge** and
   create a one-time pairing code.
5. Open the extension popup, confirm the backend URL, paste the pairing code,
   and select **Pair extension**.
6. Sign in to each platform in normal browser tabs, then use **Discover
   accounts** in CLIPTORA. Complete MFA, CAPTCHA, channel selection, and any
   platform confirmation manually when requested.

The popup shows connection health, discovered accounts/channels, queued jobs,
progress, logs, cancellation, and actions to open or verify an account.

## Security and execution model

- Pairing codes expire after 10 minutes and can be used only once.
- The backend returns a per-installation secret encrypted at rest in MySQL.
- Every WebSocket connection uses an HMAC timestamp and one-time nonce.
- Jobs are validated against provider, operation, domain, account, and media
  ownership allowlists. Idempotency keys prevent duplicate backend jobs.
- One job per platform runs at a time; different platforms may run in parallel.
- Media uses a short-lived signed URL and Chrome's download manager. The
  backend never sends a local filesystem path to the extension.
- Browser Bridge credentials contain references only. They never reveal the
  pairing secret or browser session data through credential APIs.

Platform sites change frequently. If a supported UI flow cannot be verified
safely, the job pauses with `login_required` or `awaiting_user_action` instead
of guessing, bypassing security checks, or reporting a false success.
