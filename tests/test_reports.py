import json

import httpx
import pytest

from backend.reports import generate


EVIDENCE = {
    "case_id": "C-004", "title": "Account review", "status": "Open",
    "notes": [{"text": "Review ledger", "created_at": "2026-08-03"}],
    "transactions": [{
        "id": "TX-009", "timestamp": "2026-08-01T10:04:00Z",
        "sender": "A", "receiver": "B", "amount": 8500.50, "channel": "UPI",
        "score": 88.3, "baseline_score": 71.2,
        "explanations": [{"feature": "Amount", "value": "8,500.50", "impact": 0.65}],
        "rules": [{"name": "New recipient", "detail": "First observed transfer."}],
        "signals": [{"name": "Circular connection", "detail": "Linked accounts."}],
        "paths": [["A", "B", "A"]],
    }],
}


def test_standard_report_is_grounded_and_offline(monkeypatch):
    def reject_call(*args, **kwargs):
        pytest.fail("A standard report must run offline")

    monkeypatch.setattr(httpx.Client, "post", reject_call)
    report = generate(EVIDENCE)
    assert report["mode"] == "template"
    for text in ["TX-009", "INR 8,500.50", "A → B → A", "Review ledger", "+0.650 log-odds"]:
        assert text in report["text"]


def test_only_validated_references_enter_the_report(monkeypatch):
    monkeypatch.setenv("ARGUS_OLLAMA_HOST", "127.0.0.1")

    def reply(self, url, **options):
        assert url == "http://127.0.0.1:11434/api/chat"
        payload = json.dumps(options["json"])
        assert "Review ledger" not in payload and "TX-009" not in payload
        return httpx.Response(
            200, request=httpx.Request("POST", url),
            json={"message": {"content": '{"facts":[3,0],"check":2,"extra":"unsupported claim"}'}},
        )

    monkeypatch.setattr(httpx.Client, "post", reply)
    report = generate(EVIDENCE, use_llm=True)
    assert report["mode"] == "ollama"
    assert "unsupported claim" not in report["text"]
    assert "Compare amounts and timestamps" in report["text"]
    assert report["text"].index("relationship indicator") < report["text"].index("highest model score")


@pytest.mark.parametrize("content", ["{}", "malformed", '{"facts":[-1],"check":0}', '{"facts":[1],"check":7}'])
def test_invalid_selections_use_the_standard_report(monkeypatch, content):
    monkeypatch.setenv("ARGUS_OLLAMA_HOST", "127.0.0.1")

    def reply(self, url, **options):
        return httpx.Response(200, request=httpx.Request("POST", url), json={"message": {"content": content}})

    monkeypatch.setattr(httpx.Client, "post", reply)
    report = generate(EVIDENCE, use_llm=True)
    assert report["mode"] == "template" and report["warning"]
    assert report["text"] == generate(EVIDENCE)["text"]


def test_configuration_cannot_forward_case_data_to_an_arbitrary_host(monkeypatch):
    monkeypatch.setenv("ARGUS_OLLAMA_HOST", "external.example")

    def reject_call(*args, **kwargs):
        pytest.fail("Off-device URL")

    monkeypatch.setattr(httpx.Client, "post", reject_call)
    assert generate(EVIDENCE, use_llm=True)["mode"] == "template"
    empty = generate({**EVIDENCE, "transactions": []}, use_llm=True)
    assert empty["warning"] and "No transactions" in empty["text"]
