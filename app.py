"""Azure App Service entrypoint.

The application code lives in backend/main.py. This thin adapter lets Azure/Oryx
detect and import the FastAPI app from the deployment root while keeping the
original project layout intact.
"""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402
