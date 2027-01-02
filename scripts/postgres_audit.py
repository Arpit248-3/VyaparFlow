"""Run PostgreSQL integration tests on a fresh loopback-only cluster."""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic, sleep

import httpx


def main():
    pg = Path(os.environ.get("VYAPARFLOW_PG_BIN", "C:/Program Files/PostgreSQL/18/bin"))
    extension = ".exe" if os.name == "nt" else ""
    init = pg / ("initdb" + extension)
    ctl = pg / ("pg_ctl" + extension)
    if not init.is_file() or not ctl.is_file():
        raise SystemExit("Set VYAPARFLOW_PG_BIN to the PostgreSQL binary directory")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    cache = Path(".cache").resolve()
    cache.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=cache, prefix="pg-audit-"))
    data = root / "data"
    password = secrets.token_urlsafe(32)
    pwfile = root / "password"
    pwfile.write_text(password + "\n", encoding="ascii")
    # The cluster must be the only database visible to the migration and test
    # processes, even when the parent shell is configured for a hosted preview.
    env = {
        key: value for key, value in os.environ.items()
        if key.upper() not in {
            "PREVIEW_DATABASE_URL", "PRODUCTION_DATABASE_URL", "REQUIRE_PREVIEW",
            "DATABASE_URL", "MIGRATION_DATABASE_URL",
            "EVALUATOR_DATABASE_URL", "HOSTED_PROFILE", "OWNER_ACCESS_PASSWORD", "VERCEL_ENV",
        }
    }
    env.update({
        "GEMINI_API_KEY": "",
        "GROQ_API_KEY": "",
        "WISPR_FLOW_API_KEY": "",
        "GROQ_FALLBACK_ENABLED": "false",
    })
    start = [
        ctl, "-D", data, "-l", root / "postgres.log",
        "-o", f"-h 127.0.0.1 -p {port}", "-w", "start",
    ]
    stop = [ctl, "-D", data, "-m", "fast", "-w", "stop"]
    psql = [pg / ("psql" + extension), "-h", "127.0.0.1", "-p", str(port),
            "-U", "vf_audit", "-d", "postgres", "-X", "-v", "ON_ERROR_STOP=1", "-Atc"]
    psql_env = {**env, "PGPASSWORD": password}
    running = False
    try:
        subprocess.run(
            [
                init,
                "-D",
                data,
                "--username=vf_audit",
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
                "--pwfile=" + str(pwfile),
            ],
            check=True,
            env=env,
            stdout=subprocess.DEVNULL,
        )
        pwfile.unlink()
        subprocess.run(start, check=True, env=env)
        running = True
        subprocess.run([*psql, "SHOW server_version"], env=psql_env, check=True)
        if "--probe" in sys.argv:
            return
        driver = "psycopg" if "--psycopg" in sys.argv else "pg8000"
        url = f"postgresql+{driver}://vf_audit:{password}@127.0.0.1:{port}/postgres"
        env.update(APP_ENV="test", DATABASE_URL=url, MIGRATION_DATABASE_URL=url)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env
        )
        subprocess.run([sys.executable, "-m", "alembic", "check"], check=True, env=env)
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/backend/test_postgres.py"],
            check=True,
            env=env,
        )
        if "--deployment-smoke" in sys.argv:
            run_deployment_smoke({**env, "APP_ENV": "production"}, root)
            before = committed_smoke_records(psql, psql_env)
            if not before:
                raise SystemExit("Smoke order missing from the isolated cluster before restart.")
            subprocess.run(stop, check=True, env=env)
            running = False
            subprocess.run(start, check=True, env=env)
            running = True
            if committed_smoke_records(psql, psql_env) != before:
                raise SystemExit("Committed smoke records did not survive PostgreSQL restart.")
            print("PostgreSQL restart preserved the committed order, payment and reservations.")
    finally:
        if running:
            subprocess.run(stop, check=True, env=env)
        if root.parent == cache and root.name.startswith("pg-audit-"):
            shutil.rmtree(root)


def committed_smoke_records(psql, env):
    result = subprocess.run(
        [*psql, """
        SELECT o.id, o.revision, o.total_paise, o.stage,
               (SELECT sum(p.amount_paise) FROM payments p
                WHERE p.order_id = o.id AND p.status = 'verified'),
               (SELECT sum(r.amount) FROM reservations r WHERE r.order_id = o.id)
        FROM orders o WHERE o.customer = 'Preview smoke sample' ORDER BY o.id
        """],
        env=env,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


def run_deployment_smoke(env, root):
    if not Path("dist/index.html").is_file():
        raise SystemExit("Run npm run build before testing the deployment entrypoint.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    # Production settings read .env from the current directory. Start from
    # the disposable cluster directory and import the project by absolute path.
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "scripts.postgres_audit:smoke_app",
         "--factory", "--app-dir", str(Path.cwd()), "--host", "127.0.0.1",
         "--port", str(port), "--no-access-log"],
        cwd=root,
        env=env,
    )
    try:
        deadline = monotonic() + 20
        while monotonic() < deadline and server.poll() is None:
            try:
                if httpx.get(url + "/api/ready", timeout=2).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            sleep(0.2)
        else:
            raise SystemExit("Production ASGI entrypoint did not report ready.")
        subprocess.run(["node", "scripts/deployment_smoke.mjs", url], env=env, check=True)
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=10)


def smoke_app():
    """Fail before importing the ASGI app if settings selected another database."""
    from sqlalchemy.engine import make_url

    from backend.config import settings

    target = settings.database_url.get_secret_value()
    if target != os.environ["DATABASE_URL"] or make_url(target).host != "127.0.0.1":
        raise RuntimeError("Smoke tests require the isolated loopback database.")

    from backend.vercel import app

    return app


if __name__ == "__main__":
    main()
