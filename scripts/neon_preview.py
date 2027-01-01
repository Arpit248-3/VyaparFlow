"""Validate dedicated Neon preview URLs before running Alembic."""

import argparse
import os
import subprocess
import sys

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def check_connection(name, host, database):
    try:
        url = make_url(os.environ.get(name, ""))
    except (ArgumentError, ValueError):
        raise SystemExit(f"{name} is missing or invalid.") from None
    if url.drivername != "postgresql+psycopg" or url.host != host or url.database != database:
        raise SystemExit(f"{name} does not match the expected preview host, database and driver.")
    if (
        url.query.get("sslmode") not in ("require", "verify-ca", "verify-full")
        or url.query.get("channel_binding") != "require"
        or not url.username
        or not url.password
    ):
        raise SystemExit(f"{name} must use credentials, TLS and required channel binding.")
    return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--direct-host", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--apply", action="store_true", help="Migrate the verified preview database.")
    args = parser.parse_args()
    endpoint, separator, region = args.direct_host.partition(".")
    if not separator or not region.endswith(".neon.tech") or endpoint.endswith("-pooler"):
        raise SystemExit("Supply the direct host for the authorized Neon preview branch.")
    pooled_host = f"{endpoint}-pooler.{region}"
    runtime = check_connection("DATABASE_URL", pooled_host, args.database)
    migration = check_connection("MIGRATION_DATABASE_URL", args.direct_host, args.database)
    if runtime.username == migration.username:
        raise SystemExit("Use an application role separate from the migration owner.")
    if args.apply:
        env = {**os.environ, "APP_ENV": "production"}
        for command in (["upgrade", "head"], ["current"], ["check"]):
            subprocess.run([sys.executable, "-m", "alembic", *command], env=env, check=True)
    else:
        print("Preview URLs match the supplied endpoint and database. Offline check passed.")


if __name__ == "__main__":
    main()
