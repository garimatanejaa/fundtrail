import pytest

from fundtrail.agent.llm import load_env, chat_model


def test_env_file_fills_only_what_is_missing(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text('# note\nOPENROUTER_API_KEY="from-file"\nFUNDTRAIL_MODEL=a/b\n')
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("FUNDTRAIL_MODEL", "from-shell")
    env = load_env(path)
    assert (env["OPENROUTER_API_KEY"], env["FUNDTRAIL_MODEL"]) == ("from-file", "from-shell")


def test_missing_key_says_what_to_do():
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY.*\\.env"):
        chat_model({})


def test_model_points_at_openrouter():
    model = chat_model({"OPENROUTER_API_KEY": "k"})
    assert model.model_name == "anthropic/claude-opus-5.6"
    assert str(model.openai_api_base) == "https://openrouter.ai/api/v1"


def test_another_provider_is_set_with_url_key_and_model():
    model = chat_model({"FUNDTRAIL_BASE_URL": "https://example.test/v1", "FUNDTRAIL_API_KEY": "k",
                        "FUNDTRAIL_MODEL": "some/model"})
    assert (model.model_name, str(model.openai_api_base)) == ("some/model", "https://example.test/v1")


def test_openrouter_key_is_never_sent_to_another_provider():
    model = chat_model({"FUNDTRAIL_BASE_URL": "http://localhost:11434/v1", "FUNDTRAIL_MODEL": "m",
                        "OPENROUTER_API_KEY": "secret"})
    assert model.openai_api_key.get_secret_value() == "not-needed"


def test_another_provider_needs_a_model_name():
    with pytest.raises(SystemExit, match="FUNDTRAIL_MODEL"):
        chat_model({"FUNDTRAIL_BASE_URL": "https://example.test/v1"})
