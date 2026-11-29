import base64
import threading
import time
from io import BytesIO

import pytest
from PIL import Image

import config
import services.image_translation as translation


def png():
    output = BytesIO()
    Image.new("RGB", (320, 240), "white").save(output, "PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "XIAOXIN_IMAGE_API_KEY", "test-key")
    return translation.TranslationService(str(tmp_path))


def create(service, count=1):
    return service.create({"images": [{"name": "sample.png", "data": png()} for _ in range(count)]})


def wait(service, job_id):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with service.lock:
            if job_id not in service.active:
                return service.store.get(job_id)
        time.sleep(.01)
    raise AssertionError("worker did not complete")


def test_translation_saves_image_and_exact_edited_text(service, monkeypatch):
    job = create(service)
    row = {"source": "灯", "target": "Лампа", "position": "顶部", "uncertain": False}
    job["items"][0]["lines"] = [row]
    service.store.upsert(job["job_id"], job)
    captured = []
    monkeypatch.setattr(translation, "submit_secondary", lambda image, prompt, *a, **kw: captured.append((image, prompt, kw)) or {"success": True, "b64": png()})
    service.start(job["job_id"], {"indexes": [0], "edits": {"0": [dict(row, target="Настенный светильник")]}})
    final = wait(service, job["job_id"])
    assert final["status"] == "finished" and final["done"] == 1
    assert "Настенный светильник" in captured[0][1]
    assert captured[0][0].startswith("data:image/png;base64,")
    assert captured[0][2]["size"] == "320x240"
    assert len(final["items"][0]["versions"]) == 1
    assert (service.root + final["items"][0]["result"]["url"])
    with Image.open(service.root + final["items"][0]["result"]["url"]) as image:
        assert image.size == (320, 240)


def test_auto_analysis_blocks_uncertain_text_before_paid_generation(service, monkeypatch):
    job = create(service)
    monkeypatch.setattr(translation, "analyze_image", lambda *a: [{"source": "?", "target": "", "position": "top", "uncertain": True}])
    def unexpected(*a, **kw):
        raise AssertionError("generation must not run")
    monkeypatch.setattr(translation, "submit_secondary", unexpected)
    service.start(job["job_id"], {"indexes": [0]})
    final = wait(service, job["job_id"])
    assert final["items"][0]["status"] == "failed"
    assert "模糊" in final["items"][0]["error"]


def test_partial_failure_retry_preserves_success_and_previous_version(service, monkeypatch):
    job = create(service, 2)
    options = dict(job["options"], direct=True)
    responses = iter([{"success": True, "b64": png()}, {"success": False, "error": "timeout"}, {"success": True, "b64": png()}])
    monkeypatch.setattr(translation, "submit_secondary", lambda *a, **kw: next(responses))
    service.start(job["job_id"], {"indexes": [0, 1], "options": options})
    first = wait(service, job["job_id"])
    assert first["done"] == 1 and first["failed"] == 1
    service.start(job["job_id"], {"indexes": [1]})
    final = wait(service, job["job_id"])
    assert final["done"] == 2 and final["failed"] == 0
    assert final["items"][0]["result"] == first["items"][0]["result"]


def test_target_change_invalidates_previous_translation(service, monkeypatch):
    job = create(service)
    job["items"][0]["lines"] = [{"source": "灯", "target": "旧译文", "position": "", "uncertain": False}]
    service.store.upsert(job["job_id"], job)
    monkeypatch.setattr(translation, "analyze_image", lambda image, options: [{"source": "灯", "target": options["target"], "position": "", "uncertain": False}])
    service.start(job["job_id"], {"action": "recognize", "indexes": [0], "options": dict(job["options"], target="en")})
    final = wait(service, job["job_id"])
    assert final["items"][0]["lines"][0]["target"] == "en"


def test_duplicate_submission_rejected(service, monkeypatch):
    job = create(service)
    gate = threading.Event()
    monkeypatch.setattr(translation, "analyze_image", lambda *a: (gate.wait(3), [])[1])
    service.start(job["job_id"], {"action": "recognize", "indexes": [0]})
    try:
        with pytest.raises(ValueError, match="仍在处理"):
            service.start(job["job_id"], {"indexes": [0]})
    finally:
        gate.set()
    wait(service, job["job_id"])


def test_restart_marks_interrupted_without_resubmitting(service):
    job = create(service)
    job["status"] = "running"
    job["items"][0]["status"] = "translating"
    service.store.upsert(job["job_id"], job)
    restarted = translation.TranslationService(service.root)
    final = restarted.store.get(job["job_id"])
    assert final["status"] == "interrupted"
    assert final["items"][0]["status"] == "interrupted"


@pytest.mark.parametrize("data", [{"images": []}, {"images": [{"data": "invalid"}]}, {"images": [{"data": "eA=="}]}, {"target": [], "images": []}])
def test_invalid_images_or_options_rejected(service, data):
    with pytest.raises(ValueError):
        service.create(data)


def test_routes_do_not_mix_translation_with_product_history(service, monkeypatch):
    import translation_routes
    from app import app
    monkeypatch.setattr(translation_routes, "service", service)
    client = app.test_client()
    response = client.post("/api/translation/jobs", json={"images": [{"data": png()}]})
    assert response.status_code == 200
    job_id = response.json["job_id"]
    assert client.get("/api/translation/jobs/" + job_id).json["mode"] == "translation"
    assert any(j["job_id"] == job_id for j in client.get("/api/translation/jobs").json["items"])
    assert client.get("/api/history/" + job_id).status_code == 404
    assert client.get("/api/translation/jobs/unknown").status_code == 404


def test_folder_import_translates_all_images_over_old_limit(service, monkeypatch):
    names = ["目录/子目录/商品{0}.png".format(i) for i in range(12)]
    job = service.create_import({"names": names, "direct": True})
    raw = base64.b64decode(png())
    for i in range(12):
        assert service.upload(job["job_id"], i, raw)["status"] == "draft"
    calls = []
    monkeypatch.setattr(translation, "submit_secondary", lambda *a, **kw: calls.append(a) or {"success": True, "b64": png()})
    service.start(job["job_id"], {"indexes": list(range(12))})
    final = wait(service, job["job_id"])
    assert final["done"] == 12 and len(calls) == 12
    assert [i["name"] for i in final["items"]] == names


def test_incomplete_folder_cannot_start_and_repeated_upload_is_idempotent(service):
    job = service.create_import({"names": ["folder/a.png", "folder/sub/b.png"]})
    first = service.upload(job["job_id"], 0, base64.b64decode(png()))
    assert service.upload(job["job_id"], 0, b"different file") == first
    with pytest.raises(ValueError, match="未完成上传"):
        service.start(job["job_id"], {"indexes": [0]})
    restarted = translation.TranslationService(service.root)
    assert restarted.store.get(job["job_id"])["items"][1]["status"] == "awaiting_upload"


def test_corrupt_image_reported_and_valid_folder_images_can_continue(service, monkeypatch):
    job = service.create_import({"names": ["good.png", "broken.png"], "direct": True})
    service.upload(job["job_id"], 0, base64.b64decode(png()))
    invalid = service.upload(job["job_id"], 1, b"broken")
    assert invalid["status"] == "upload_error" and invalid["error"]
    monkeypatch.setattr(translation, "submit_secondary", lambda *a, **kw: {"success": True, "b64": png()})
    service.start(job["job_id"], {"indexes": [0]})
    final = wait(service, job["job_id"])
    assert final["done"] == 1 and final["failed"] == 1


def test_multipart_import_routes_and_invalid_slots(service, monkeypatch):
    import translation_routes
    from app import app
    monkeypatch.setattr(translation_routes, "service", service)
    client = app.test_client()
    job = client.post("/api/translation/imports", json={"names": ["目录/a.png"]}).json
    url = "/api/translation/jobs/" + job["job_id"] + "/images/0"
    response = client.post(url, data={"image": (BytesIO(base64.b64decode(png())), "a.png")})
    assert response.status_code == 200
    assert response.json["item"]["name"] == "目录/a.png"
    assert client.post(url, data={}).status_code == 400
    with pytest.raises(ValueError):
        service.upload(job["job_id"], 3, b"invalid")
