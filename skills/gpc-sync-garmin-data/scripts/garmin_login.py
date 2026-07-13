#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["garminconnect>=0.2.0"]
# ///
"""garmin_login -- the one place Garmin Connect credentials are ever entered.

Run this yourself, directly in your own terminal. Never paste a Garmin
password into a chat with an agent -- that's exactly the exposure this
script exists to avoid. It asks for your email and password (and an MFA
code if Garmin requires one), logs in once via python-garminconnect, and
caches the resulting session token to --token-dir. From then on,
gpc-sync-garmin-data and gpc-upload-workout reuse that cached token
silently and never ask for credentials themselves -- if the cache goes
stale, they fail loudly and tell you to re-run this script.

Usage:
  uv run scripts/garmin_login.py --token-dir /path/to/garmin-session
  uv run scripts/garmin_login.py --token-dir /path/to/garmin-session --email me@example.com
"""
from __future__ import annotations

import argparse
import getpass
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--token-dir", required=True, help="Directory to store/reuse the Garmin session token.")
    parser.add_argument("--email", help="Garmin Connect account email. Prompted if omitted.")
    args = parser.parse_args()

    try:
        from garminconnect import Garmin
    except ImportError:
        print(
            "The 'garminconnect' package isn't available. Run this script with "
            "'uv run scripts/garmin_login.py ...' so uv installs it automatically "
            "from the inline PEP 723 metadata above.",
            file=sys.stderr,
        )
        return 1

    email = args.email or input("Garmin Connect email: ").strip()
    password = getpass.getpass("Garmin Connect password (not shown): ")

    def prompt_mfa() -> str:
        return input("Enter the MFA code Garmin just sent you: ").strip()

    print(f"Logging in as {email}...", file=sys.stderr)
    try:
        client = Garmin(email=email, password=password, prompt_mfa=prompt_mfa)
        client.login(args.token_dir)
    except Exception as exc:  # noqa: BLE001 -- surfacing any auth failure verbatim is the point
        print(f"Login failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"Logged in and cached the session at {args.token_dir}. "
        "gpc-sync-garmin-data and gpc-upload-workout will reuse it silently from now on."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
