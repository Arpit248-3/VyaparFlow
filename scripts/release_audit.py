"""Check the files a clean VyaparFlow repository would stage without staging them."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from dotenv import dotenv_values

ROOT_FILES = {
    ".env.example", ".gitignore", ".npmrc", ".vercelignore", "AGENTS.md",
    "CHANGELOG.md", "README.md", "alembic.ini", "eslint.config.js", "index.html",
    "package-lock.json", "package.json", "playwright.config.ts", "pyproject.toml",
    "tsconfig.json", "uv.lock", "vercel.json", "vite.config.ts",
}
SOURCE_DIRS = {".agents", "contracts", "public", "backend", "docs", "migrations", "qumi-app", "scripts", "src", "tests"}
MUST_IGNORE = (
    ".env", ".env.preview.local", ".vercel/project.json", ".neon/connection",
    ".aws/credentials", ".cache/capture.png", ".venv/pyvenv.cfg", "dist/index.html",
    "node_modules/dependency/index.js", "sample.sqlite3-wal", "vyaparflow.db",
    "vyaparflow.db-shm", "test-results/.last-run.json", "private.pem",
    "src/voice.wav", "docs/recording.webm", "tests/private.ogg",
    "docs/phases/PREFLIGHT_HISTORY.md",
)


def git(*args, data=None):
    return subprocess.run(
        ["git", *args], input=data, capture_output=True, check=True
    ).stdout


def is_local_data_or_recording(path: Path, content: bytes) -> bool:
    if content.startswith(b"RIFF"):
        # WebP photos share the RIFF container used by WAV recordings.
        return not (
            path.suffix.lower() == ".webp"
            and content[8:12] == b"WEBP"
            and content[12:16] in (b"VP8 ", b"VP8L", b"VP8X")
            and int.from_bytes(content[4:8], "little") + 8 == len(content)
        )
    return content.startswith((b"SQLite format 3\0", b"OggS", b"\x1a\x45\xdf\xa3", b"fLaC", b"ID3"))


def main():
    root = Path(__file__).resolve().parents[1]
    local = root / ".cache"
    local.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=local, prefix="release-audit-") as directory:
        git("init", "--bare", "--quiet", directory)
        command = (
            "--git-dir", directory, "--work-tree", str(root), "-c",
            f"core.excludesFile={os.devnull}",
        )
        ignored = git(
            *command, "check-ignore", "--no-index", "-z", "--stdin",
            data=b"".join(path.encode() + b"\0" for path in MUST_IGNORE),
        )
        if set(ignored.rstrip(b"\0").decode().split("\0")) != set(MUST_IGNORE):
            raise SystemExit("Repository ignore rules missed a required private or generated path.")
        raw_paths = git(*command, "ls-files", "--others", "--exclude-standard", "-z")

    paths = [Path(path) for path in raw_paths.decode("utf-8").split("\0") if path]
    unexpected = [
        str(path) for path in paths
        if str(path) not in ROOT_FILES and path.parts[0] not in SOURCE_DIRS
    ]
    if unexpected:
        raise SystemExit("Review unexpected release paths: " + ", ".join(unexpected))
    if Path(".env.example") not in paths:
        raise SystemExit("The public environment template is missing from the release.")

    keys = {"GEMINI_API_KEY", "GROQ_API_KEY", "VERCEL_AUTOMATION_BYPASS_SECRET"}
    secrets = {str(Path.home()), Path.home().as_posix()}
    for values in (dotenv_values(root / ".env"), os.environ):
        secrets.update(values.get(key) for key in values if key in keys or key.endswith(("_KEY", "_TOKEN", "_SECRET")))
        for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL", "PREVIEW_DATABASE_URL", "PRODUCTION_DATABASE_URL"):
            value = values.get(key)
            if value and value.startswith("postgresql"):
                secrets.add(value)
                password = urlsplit(value).password
                if password:
                    secrets.add(unquote(password))
    needles = [value.encode() for value in secrets if value and len(value) >= 8]
    built_files = [path for path in (root / "dist").rglob("*") if path.is_file()]
    for path in [root / name for name in paths] + built_files:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise SystemExit("The release contains a linked file.")
        content = path.read_bytes()
        if (
            is_local_data_or_recording(path, content)
            or path.suffix.lower() in {".wav", ".webm", ".ogg", ".m4a", ".mp3", ".flac", ".opus", ".aac"}
            or b"-----BEGIN " + b"PRIVATE KEY-----" in content
            or any(needle in content for needle in needles)
        ):
            raise SystemExit("Sensitive content detected. Review the release before staging.")
    print(f"Checked {len(paths)} release files and {len(built_files)} built assets.")
    print("No configured secrets, profile paths, SQLite data or supported audio detected.")


if __name__ == "__main__":
    main()
