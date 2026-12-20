# CLIPTORA Telegram Assistant

## Architecture audit

CLIPTORA already had a durable Telegram polling worker, per-token SQLite update queues,
encrypted Telegram credentials, trigger routing, event normalization, attachment download,
interactive conversation sessions, inline/reply keyboard builders, progress message editing,
Telethon, Telegraph, and Telegram workflow nodes. The assistant work extends those services;
it does not introduce a second poller or credential store.

The worker groups workflow triggers and Bot Manager profiles by a SHA-256 token fingerprint.
The token itself is never logged or returned by an API. Update IDs remain bot-scoped and are
stored before dispatch, preventing replay after a restart.

## Implemented management features

- Multiple bot profiles backed by existing encrypted `credentials` rows.
- Connection testing through `getMe`, without returning token material.
- Bot name, description, and short-description updates.
- Native Telegram command synchronization with scopes and language codes.
- Default command capability catalog; unsupported commands are imported disabled.
- Custom workflow, information, menu, saved-message, internal-operation, assistant-tool,
  and conversation action schemas.
- Bot-level Telegram user allowlists, roles, and tool-specific permissions.
- Saved message CRUD, categories, favorites, duplication, variables, defaults, and preview.
- Owner-scoped activity history.
- Deterministic English, French, Arabic, and common Darija metadata key aliases.
- Manual, AI Generate, Smart Merge, AI Improve, and Ask If Missing metadata resolution,
  including source provenance and locked manual values.
- Real read-only `/projects`, `/project`, `/workflows`, `/workflow`, `/status`, `/progress`,
  `/files`, `/history`, `/errors`, `/memory`, `/templates`, `/settings`, and `/system`
  responses for authorized registry users.
- Authorized custom workflow commands dispatched through the existing workflow engine.
- Runtime command input mappings, with a no-execution preview in Bot Manager.
- Authorized attachment import for Telegram images, videos, audio, voice notes, documents,
  JSON, text, CSV, and subtitle files. Imports are size/signature/path checked and stored as
  project media; media groups received in one polling batch are dispatched as one event.
- Telegram inputs flow through `core.project_context` into publication metadata and remain
  available to downstream nodes through the existing `{{ node.field }}` expression syntax.
- Durable interactive waits release their execution thread in `waiting_input`, persist replies,
  and continue the same run after a matching private-chat reply or callback.
- `/status` and `/progress` read real engine node summaries. Percentages and ETA are shown only
  when the engine or active node reported them; otherwise the response says indeterminate or
  unavailable. Workflow progress subscriptions edit the same persistent Telegram message.
- Persistent visual menus support inline and reply keyboards, explicit rows/columns, nested and
  back actions, pagination, dynamic labels, favorites, duplication, native preview, and routing
  callback buttons through the authorized command registry.
- Authorized `/cancel`, `/retry`, `/resume`, and `/skip` commands control the same persisted runs
  shown by the web UI. Recovery creates a new append-only run linked to the selected historical run.
- `/screenshot [run_id]` renders a private PNG graph from the persisted workflow snapshot and node
  results, then uploads it directly to the authorized Telegram chat without exposing storage paths.

## API inventory

All endpoints require the existing CLIPTORA authenticated session and CSRF protection.

- `GET /api/v1/telegram-assistant/capabilities`
- `GET|POST /api/v1/telegram-assistant/bots`
- `PATCH /api/v1/telegram-assistant/bots/{bot_id}`
- `POST /api/v1/telegram-assistant/bots/{bot_id}/test`
- `PATCH /api/v1/telegram-assistant/bots/{bot_id}/identity`
- `GET|POST /api/v1/telegram-assistant/bots/{bot_id}/commands`
- `PUT|DELETE /api/v1/telegram-assistant/bots/{bot_id}/commands/{command_id}`
- `POST /api/v1/telegram-assistant/bots/{bot_id}/commands/{command_id}/preview`
- `POST /api/v1/telegram-assistant/bots/{bot_id}/commands/defaults`
- `POST /api/v1/telegram-assistant/bots/{bot_id}/commands/sync`
- `GET|PUT /api/v1/telegram-assistant/bots/{bot_id}/permissions`
- `DELETE /api/v1/telegram-assistant/bots/{bot_id}/permissions/{permission_id}`
- `GET|POST /api/v1/telegram-assistant/templates`
- `PUT|DELETE /api/v1/telegram-assistant/templates/{template_id}`
- `POST /api/v1/telegram-assistant/templates/{template_id}/duplicate`
- `POST /api/v1/telegram-assistant/templates/{template_id}/preview`
- `GET|POST /api/v1/telegram-assistant/menus`
- `PUT|DELETE /api/v1/telegram-assistant/menus/{menu_id}`
- `POST /api/v1/telegram-assistant/menus/{menu_id}/duplicate`
- `POST /api/v1/telegram-assistant/menus/{menu_id}/preview`
- `GET /api/v1/telegram-assistant/activity`

## Configuration

1. Create a Telegram credential through the existing credential API or settings flow.
2. Open **Settings → Telegram Bot Manager** and add a profile for that credential.
3. Test the connection.
4. Add at least one Telegram numeric user ID under **Permissions**. Grant only the required
   operations; `admin` intentionally permits every registered operation.
5. Import the default catalog or create a custom command. Import keeps unavailable operations
   disabled.
6. Synchronize commands. Telegram displays enabled commands when a user types `/`.
7. Run `python -m app.workers.TelegramWorkflowRunner` as the single Telegram gateway process.

For a workflow command, select a real owned workflow and grant `workflows.run`. If confirmation
is enabled, the invocation must include `confirm`. Workflow trigger, credential, project link,
ownership, and permission are revalidated immediately before the run is queued.

## Workflow compatibility

[`examples/conclution-film-telegram-assistant.json`](../examples/conclution-film-telegram-assistant.json)
is generated from the installed 23-node `conclution film` definition and validates against the
current registry. Chat IDs, test chat IDs, and credential IDs are intentionally cleared. Select
an encrypted Telegram credential and configure explicit chat/user allowlists after importing.

Disabled Telegram trigger nodes no longer make the active trigger ambiguous. Exactly one enabled,
matching root trigger is dispatched; unrelated roots are not executed.

## Deliberately disabled operations

The `/approve`, `/reject`, and `/pause` catalog entries remain disabled. The repository does not
yet have a persistent publication approval aggregate or a safe engine-level pause checkpoint, so
enabling those commands would advertise unsafe partial behavior. The menu builder is available
independently and routes actions through existing permission checks. Webhook ingestion,
voice transcription, AI knowledge-tool execution, and scheduled reports
are also outside this worker's implemented surface.
