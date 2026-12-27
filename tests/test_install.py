import os
import subprocess
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "install.sh"


def archive(path: Path, content: str, name: str = "FundTrail.app/Contents/MacOS/FundTrail") -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(name, content)
    return path


def install(apps: Path, zipped: Path | None = None, *args: str):
    env = {**os.environ, "FUNDTRAIL_APPS": str(apps), "FUNDTRAIL_ZIP": str(zipped or "")}
    return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True)


@pytest.fixture
def apps(tmp_path):
    folder = tmp_path / "My Apps"
    folder.mkdir()
    (folder / "Other.app").mkdir()
    return folder


def program(apps: Path) -> Path:
    return apps / "FundTrail.app/Contents/MacOS/FundTrail"


def test_installs_and_replaces_an_older_copy(apps, tmp_path):
    assert install(apps, archive(tmp_path / "1.zip", "one")).returncode == 0
    assert install(apps, archive(tmp_path / "2.zip", "two")).returncode == 0
    assert program(apps).read_text() == "two"


def test_uninstall_removes_only_the_app(apps, tmp_path):
    install(apps, archive(tmp_path / "1.zip", "one"))
    result = install(apps, None, "--uninstall")
    assert result.returncode == 0
    assert sorted(p.name for p in apps.iterdir()) == ["Other.app"]
    assert "Application Support/FundTrail" in result.stdout


def test_a_wrong_download_leaves_the_old_app(apps, tmp_path):
    install(apps, archive(tmp_path / "1.zip", "one"))
    assert install(apps, archive(tmp_path / "bad.zip", "x", "something.txt")).returncode != 0
    (tmp_path / "broken.zip").write_text("not a zip")
    assert install(apps, tmp_path / "broken.zip").returncode != 0
    assert program(apps).read_text() == "one"
