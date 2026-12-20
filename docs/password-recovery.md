# Cliptora password recovery

The existing password reset endpoints use the `password_resets` table. The API sends recovery messages through SMTP in a FastAPI background task. The response confirms receipt of a request. It cannot confirm delivery.

## Configure mail

1. Set these variables in the backend environment or the untracked `backend/.env`. For Docker Compose use the file passed to `--env-file` and set `CLIPTORA_ENVIRONMENT` in place of `ENVIRONMENT`. Keep any existing database and session settings.

   ```dotenv
   ENVIRONMENT=production
   FRONTEND_ORIGIN=https://app.example.com
   SMTP_HOST=smtp.example.com
   SMTP_PORT=587
   SMTP_SECURITY=starttls
   SMTP_FROM=support@example.com
   SMTP_USERNAME=
   SMTP_PASSWORD=
   ```

2. Replace the example values. Use the public frontend origin without a path. Use a single sender address authorized by your mail provider. For implicit TLS, choose `SMTP_SECURITY=ssl` and the provider's TLS port, typically 465. Supply both credentials through the deployment's secret store if the relay requires authentication. Keep the password out of version control.
3. Restart the backend when there are no active jobs. Restarting this application can interrupt workflow executions.
4. On a test deployment, request a link for a test account and open the email in a controlled inbox. The link should open the new password form. A successful change invalidates all previous links and sessions for that account.

## Delivery and troubleshooting

- A missing mail server, invalid sender or unsupported frontend origin returns HTTP 503 before account lookup. HTTP origins are supported only for loopback development.
- Links expire after 30 minutes. The sender skips repeat requests within a minute and limits an account to five unexpired links. An SMTP failure removes the new link. Earlier valid links remain usable.
- Check `storage/logs/cliptora.log` for the delivery error type. The background task has no persistent queue or automatic retries. If the process stops during delivery, request another link after the cooldown.
- Keep the fragment after `#` intact. It contains the token the browser submits to the reset endpoint. Avoid sharing links or recording them in tickets.
- On a private, isolated workstation only, development mode supports `ALLOW_LOCAL_RESET_LINKS=true` with a loopback frontend origin and no SMTP host. This exposes a reset link in the API response to anyone who can reach that installation. It is off by default. Leave it off on shared machines, public servers and network-accessible development servers.
