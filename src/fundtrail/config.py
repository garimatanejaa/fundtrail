import os
from pathlib import Path

RELATIONS = Path("data/relations.yaml")
API_URL = "http://127.0.0.1:8000"


def home() -> Path:
    """Where FundTrail keeps what it writes."""
    default = Path.home() / "Library" / "Application Support" / "FundTrail"
    return Path(os.environ.get("FUNDTRAIL_HOME") or default)


def database() -> Path:
    return home() / "fundtrail.db"
