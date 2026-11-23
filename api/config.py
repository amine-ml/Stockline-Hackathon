"""Settings for the API, read from the repo-root .env file."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

API_DIR = Path(__file__).resolve().parent
REPO_ROOT = API_DIR.parent
load_dotenv(REPO_ROOT / ".env")

# Make the shared `contracts` package (and later `core`) importable from api/.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# "simulator": fake phone page, nothing leaves the PC. "meta": real WhatsApp Cloud API.
WHATSAPP_MODE = os.getenv("WHATSAPP_MODE", "simulator").strip().lower()

META_WA_TOKEN = os.getenv("META_WA_TOKEN", "")
META_WA_PHONE_NUMBER_ID = os.getenv("META_WA_PHONE_NUMBER_ID", "")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")  # if set, incoming webhooks must be signed by Meta
META_WA_VERIFY_TOKEN = os.getenv("META_WA_VERIFY_TOKEN", "")
META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v25.0")

DATABASE_URL = os.getenv("API_DATABASE_URL", f"sqlite:///{(API_DIR / 'app.db').as_posix()}")
MEDIA_DIR = Path(os.getenv("API_MEDIA_DIR", str(API_DIR / "media")))
SEED_DIR = Path(os.getenv("API_SEED_DIR", str(REPO_ROOT / "data" / "fixtures")))
