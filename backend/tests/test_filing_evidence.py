from datetime import UTC, datetime, timedelta

from app.services import filing_evidence as evidence


def test_ingest_search(client, auth_headers, monkeypatch):
    monkeypatch.delenv("BMA_BGE_M3_PATH", raising=False)
    owner = auth_headers()
    stranger = auth_headers()
    path = "/api/research-docs/"
    earlier = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    meta = {"symbol": "abc", "source": "annual", "published_at": earlier}
    content = "Operating profit rose. लाभ बढ़ा"

    def upload():
        return client.post(path + "ingest", data=meta, files={"file": ("filing.txt", content.encode())}, headers=owner)

    assert upload().status_code == 200
    assert upload().json()["duplicate"]

    def lookup(who, **kwargs):
        return client.post(path + "search", json={"query": "profit", **kwargs}, headers=who).json()

    assert lookup(stranger)["method"] == "abstain"
    assert lookup(owner, as_of=earlier)["method"] == "abstain"
    assert lookup(owner, symbol="DEF")["method"] == "abstain"
    assert lookup(owner, query="लाभ")["citations"][0]["quote"] == content
    assert lookup(owner)["answer"] == "[1] " + content
    assert lookup(owner, query="unrelated")["method"] == "abstain"


def test_markup():
    assert "123" in evidence.extract(b'<root><profit contextRef="FY" unitRef="INR">123</profit></root>', "xml")[0][2]
    assert "ignored" not in evidence.extract(b"<body><script>ignored</script>profit rose</body>", "html")[0][2]


def test_bad_citation(monkeypatch):
    monkeypatch.setattr(evidence.ollama_service, "health", lambda: {"model_available": True, "model": "test"})

    class BadResponse:
        def json(self):
            return {"response": '{"indices":[-1]}'}

        def raise_for_status(self):
            pass

    monkeypatch.setattr(evidence.httpx, "post", lambda *a, **kw: BadResponse())
    assert evidence.answer("why", [{"quote": "Evidence"}], True)["method"] == "extractive"
