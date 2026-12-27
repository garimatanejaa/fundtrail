from pathlib import Path

from fundtrail import config
from fundtrail.rules.application.relations import load_relations


def test_everything_written_stays_under_the_chosen_folder(monkeypatch, tmp_path):
    home = tmp_path / "a b"
    monkeypatch.setenv("FUNDTRAIL_HOME", str(home))
    for path in (config.database(), config.dataset_dir(), config.pdf_dir(), config.manifest(),
                 config.urls()):
        assert path.is_relative_to(home)


def test_each_dataset_version_has_its_own_folder():
    from fundtrail.rules.infrastructure.dataset import REVISION

    assert config.dataset_dir().name == REVISION[:12]


def test_the_default_folder_is_in_application_support(monkeypatch):
    monkeypatch.delenv("FUNDTRAIL_HOME", raising=False)
    assert config.home() == Path.home() / "Library" / "Application Support" / "FundTrail"


def test_the_model_is_kept_with_the_rest_only_for_a_chosen_folder(tmp_path):
    env = {"FUNDTRAIL_HOME": str(tmp_path)}
    config.keep_model_in_home(env)
    assert env["HF_HOME"] == str(tmp_path / "model")
    for env in ({}, {"FUNDTRAIL_HOME": str(tmp_path), "HF_HOME": "/mine"}):
        before = dict(env)
        config.keep_model_in_home(env)
        assert env == before


def test_relations_ship_with_the_package(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    relations, _ = load_relations(config.RELATIONS)
    assert len(relations) == 10
