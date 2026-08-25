from fastapi.testclient import TestClient

import app.main as main_module


client = TestClient(main_module.app)


def _allow_agent(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "_agent_response",
        lambda *args, **kwargs: main_module.ChatResponse(reply="ok"),
    )


def test_image_upload_reaches_agent(monkeypatch):
    _allow_agent(monkeypatch)
    png = b"\x89PNG\r\n\x1a\n" + b"fake-image"
    response = client.post(
        "/api/chat/with-image",
        data={"question": "识别图片", "model": main_module.DEFAULT_MODEL},
        files={"image": ("screen.png", png, "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["reply"] == "ok"


def test_octet_stream_image_upload_is_normalized(monkeypatch):
    _allow_agent(monkeypatch)
    png = b"\x89PNG\r\n\x1a\n" + b"fake-image"
    response = client.post(
        "/api/chat/with-image",
        data={"question": "识别图片", "model": main_module.DEFAULT_MODEL},
        files={"image": ("screen.png", png, "application/octet-stream")},
    )
    assert response.status_code == 200
