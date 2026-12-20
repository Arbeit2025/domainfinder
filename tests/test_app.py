from unittest import mock

import app as m


def test_healthz():
    r = m.app.test_client().get("/healthz")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_index():
    r = m.app.test_client().get("/")
    assert r.status_code == 200
    assert "domainfinder" in r.get_data(as_text=True)


def test_generate_candidates():
    out = m.generate_candidates("sakuracafe", [".com"])
    assert "sakuracafe.com" in out
    assert "getsakuracafe.com" in out
    assert "sakuracafehub.com" in out
    assert all(d.endswith(".com") for d in out)


def test_generate_invalid_keyword():
    assert m.generate_candidates("bad keyword!", [".com"]) == []
    r = m.app.test_client().post("/api/generate", json={"keyword": "bad keyword!"})
    assert r.status_code == 400


def test_normalize_and_validation():
    assert m.normalize_domain("https://Example.COM/path") == "example.com"
    assert m.normalize_domain("not a domain") is None
    assert m.normalize_domain("-bad-.com") is None


def test_api_check_taken_mocked():
    with mock.patch.object(m, "rdap_status", return_value=("taken", "RDAP 200")):
        m._cache.clear()
        r = m.app.test_client().post("/api/check", json={"domains": ["example.com"]})
    assert r.status_code == 200
    assert r.get_json()["results"][0]["status"] == "taken"


def test_api_check_available_mocked():
    with mock.patch.object(m, "rdap_status", return_value=("available_likely", "RDAP 404")):
        m._cache.clear()
        r = m.app.test_client().post(
            "/api/check", json={"domains": "my-new-idea-12345.com, example.org"}
        )
    body = r.get_json()
    assert r.status_code == 200
    assert len(body["results"]) == 2
    assert all(x["status"] == "available_likely" for x in body["results"])


def test_api_check_empty_and_too_many():
    c = m.app.test_client()
    assert c.post("/api/check", json={"domains": []}).status_code == 400
    many = [f"d{i}.com" for i in range(51)]
    assert c.post("/api/check", json={"domains": many}).status_code == 400
