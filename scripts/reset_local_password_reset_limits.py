#!/usr/bin/env python3
"""Clear only local password-reset limiter buckets for development testing."""

from getpass import getpass
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / ".env", override=False)

from app.auth.dev_rate_limits import (
    _require_local_development_database,
    clear_local_password_reset_buckets,
)


def main() -> int:
    try:
        _require_local_development_database()
        email = getpass("Registered account email (input hidden): ").strip()
        clear_local_password_reset_buckets(email)
    except Exception:
        print("Could not clear local password-reset limits. Check development mode, local database, and email input.", file=sys.stderr)
        return 1
    print("Local password-reset rate-limit buckets cleared.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
