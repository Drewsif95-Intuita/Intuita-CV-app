"""
env_loader.py — load a .env file into os.environ.

Imported at the top of the scripts and the backend so you can keep your config
(including the client secret) in ONE local file instead of re-exporting variables
every terminal session.

Resolution order (first found wins):
  1. a path in the SKILLS_ENV environment variable
  2. .env in the current working directory
  3. .env in the project root (one level above this file's folder)

Real environment variables already set ALWAYS win over the .env file, so you can
still override on the command line or in a hosting platform's config.

No third-party dependency required — falls back to a tiny built-in parser if
python-dotenv isn't installed.
"""
import os
from pathlib import Path


def _find_env() -> Path | None:
    candidates = []
    if os.environ.get("SKILLS_ENV"):
        candidates.append(Path(os.environ["SKILLS_ENV"]))
    candidates.append(Path.cwd() / ".env")
    here = Path(__file__).resolve().parent
    candidates.append(here / ".env")
    candidates.append(here.parent / ".env")
    for c in candidates:
        if c.is_file():
            return c
    return None


def _parse_and_set(path: Path):
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        # strip matching surrounding quotes
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        # do not clobber a real environment variable that's already set
        os.environ.setdefault(key, val)


def load_env() -> str | None:
    """Load the .env file if present. Returns the path used, or None."""
    path = _find_env()
    if path is None:
        return None
    try:
        # prefer python-dotenv if available (handles edge cases), else built-in
        try:
            from dotenv import load_dotenv  # type: ignore
            load_dotenv(dotenv_path=path, override=False)
        except ImportError:
            _parse_and_set(path)
        return str(path)
    except Exception:
        return None
