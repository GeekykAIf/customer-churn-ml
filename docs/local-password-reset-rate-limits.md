# Local password-reset rate-limit testing

The reset endpoint keeps its normal limits everywhere: 3 requests per email per hour and 10 requests per IP per hour. For local development, you can clear the buckets for one account and loopback requests without changing those limits.

Make sure `.env` selects `APP_ENV=development` and a local database (`SQLite` or a database hosted on `localhost`/loopback). From the project root run:

```bash
venv/bin/python scripts/reset_local_password_reset_limits.py
```

The script prompts for the registered account email with terminal input hidden. It clears only that email’s password-reset bucket and password-reset buckets for loopback clients (`127.0.0.1`, `::1`, and `localhost`). It does not clear login or registration limits, reset tokens, or other users’ email buckets. It prints no email address or bucket data.

Then submit the reset form once and check Mailpit. The helper refuses to run unless `APP_ENV=development` and the configured database is local. It is a standalone CLI utility; no maintenance endpoint is added to the application. Production rate limits and request behavior are unchanged.
