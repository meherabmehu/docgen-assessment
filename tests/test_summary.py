from unittest.mock import Mock

import httpx
import pytest
from docx import Document

from app import services, summary


REQUEST = {
    "applicant_name": "Private Example",
    "address": "Private address",
    "application_date": "2026-12-01",
    "is_priority": True,
    "remarks": "Private remarks",
    "items": [{"description": "Private fee description", "amount": 15.75}],
}
FALLBACK = "This application lists 1 fee entry totaling BDT 15.75. This application is marked as priority."


def test_summary_is_omitted_by_default_and_fallback_renders_without_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    post = Mock()
    monkeypatch.setattr(summary.httpx, "post", post)

    standard = Document(services.render_document(services.build_context(REQUEST)))
    enabled = Document(services.render_document(services.build_context(REQUEST | {"include_summary": True})))

    assert all(not paragraph.text.startswith("Summary:") for paragraph in standard.paragraphs)
    assert [p.text for p in enabled.paragraphs if p.text.startswith("Summary:")] == [f"Summary: {FALLBACK}"]
    post.assert_not_called()


def test_provider_wording_is_combined_with_facts_locally(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock-test-key")
    response = httpx.Response(200, json={
        "status": "completed",
        "output": [{
            "type": "message",
            "content": [{"type": "output_text", "text": "The fee schedule has [FEE_ENTRIES] for [TOTAL]."}],
        }],
    }, request=httpx.Request("POST", summary._ENDPOINT))
    post = Mock(return_value=response)
    monkeypatch.setattr(summary.httpx, "post", post)

    context = services.build_context(REQUEST | {"include_summary": True})

    assert context["summary"] == (
        "The fee schedule has 1 fee entry for BDT 15.75. This application is marked as priority."
    )
    sent = post.call_args.kwargs["json"]
    assert sent["store"] is False
    assert all(fragment not in str(sent) for fragment in ("Private", "15.75", "2026-12-01", "BDT"))


@pytest.mark.parametrize("failure", ["timeout", "bad-response", "http-error"])
def test_provider_failures_use_the_same_fallback(monkeypatch, failure):
    monkeypatch.setenv("OPENAI_API_KEY", "mock-test-key")
    request = httpx.Request("POST", summary._ENDPOINT)
    if failure == "timeout":
        post = Mock(side_effect=httpx.ReadTimeout("server timed out", request=request))
    elif failure == "bad-response":
        post = Mock(return_value=httpx.Response(200, json={"status": "completed", "output": []}, request=request))
    else:
        post = Mock(return_value=httpx.Response(429, request=request))
    monkeypatch.setattr(summary.httpx, "post", post)

    assert services.build_context(REQUEST | {"include_summary": True})["summary"] == FALLBACK
