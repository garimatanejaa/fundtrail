import pytest

from fundtrail.agent.llm import load_env, openrouter_model


def test_env_file_fills_only_what_is_missing(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text('# note\nOPENROUTER_API_KEY="from-file"\nFUNDTRAIL_MODEL=a/b\n')
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("FUNDTRAIL_MODEL", "from-shell")
    env = load_env(path)
    assert (env["OPENROUTER_API_KEY"], env["FUNDTRAIL_MODEL"]) == ("from-file", "from-shell")


def test_missing_key_says_what_to_do():
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY.*\\.env"):
        openrouter_model({})


def test_model_points_at_openrouter():
    model = openrouter_model({"OPENROUTER_API_KEY": "k"})
    assert model.model_name == "anthropic/claude-opus-5.6"
    assert str(model.openai_api_base) == "https://openrouter.ai/api/v1"
