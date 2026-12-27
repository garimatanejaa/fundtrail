import os
from collections.abc import MutableMapping
from pathlib import Path

RELATIONS = Path(__file__).with_name("relations.yaml")  # ships inside the package
API_URL = "http://127.0.0.1:8000"


def home() -> Path:
    """Where FundTrail keeps what it writes."""
    default = Path.home() / "Library" / "Application Support" / "FundTrail"
    return Path(os.environ.get("FUNDTRAIL_HOME") or default)


def database() -> Path:
    return home() / "fundtrail.db"


def dataset_dir() -> Path:
    from fundtrail.rules.infrastructure.dataset import REVISION  # pandas is slow to import

    return home() / "dataset" / REVISION[:12]  # a new version is downloaded beside the old one


def pdf_dir() -> Path:
    return home() / "pdfs"


def manifest() -> Path:
    return home() / "manifest.csv"


def urls() -> Path:
    return home() / "urls.txt"


def keep_model_in_home(env: MutableMapping[str, str] = os.environ) -> None:
    """With a chosen folder, the search model goes there too, so removing it removes everything."""
    if env.get("FUNDTRAIL_HOME"):
        env.setdefault("HF_HOME", str(Path(env["FUNDTRAIL_HOME"]) / "model"))
