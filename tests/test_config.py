from app.config import Settings


def test_settings_trim_and_deduplicate_models():
    settings = Settings(
        available_models=" model-a,model-a, model-b ",
        default_model="model-b",
    )
    assert settings.allowed_models() == ["model-a", "model-b"]
    assert settings.validate_model(" model-a ") == "model-a"


def test_settings_rejects_unknown_model():
    settings = Settings(available_models="model-a", default_model="model-a")
    try:
        settings.validate_model("model-x")
    except ValueError as exc:
        assert "model-x" in str(exc)
    else:
        raise AssertionError("unknown model was accepted")


def test_settings_rejects_invalid_limits():
    try:
        Settings(chunk_size=32, chunk_overlap=40)
    except ValueError as exc:
        assert "chunk_overlap" in str(exc)
    else:
        raise AssertionError("invalid chunk configuration was accepted")
