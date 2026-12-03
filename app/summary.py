"""Create optional applicant summaries using locally substituted facts."""

import os

import httpx


_ENDPOINT = "https://api.openai.com/v1/responses"
_FEE_ENTRIES = "[FEE_ENTRIES]"
_TOTAL = "[TOTAL]"
_FALLBACK_TEMPLATE = "This application lists [FEE_ENTRIES] totaling [TOTAL]."
_PROMPT = (
    "Write one short, neutral sentence for a generic application fee statement. "
    "Return only the sentence. Include the exact placeholders [FEE_ENTRIES] and [TOTAL] "
    "once each, and leave all actual values blank for local substitution. "
    "Do not add names, assumptions, or other fields."
)


def _request_template(api_key: str) -> str | None:
    # The prompt is constant. The provider never receives request fields or document contents.
    try:
        response = httpx.post(
            _ENDPOINT,
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": os.getenv("OPENAI_SUMMARY_MODEL") or "gpt-4.1-mini",
                "input": _PROMPT,
                "max_output_tokens": 80,
                "store": False,
            },
            timeout=httpx.Timeout(3.0, connect=1.0),
        )
        response.raise_for_status()
        data = response.json()
        if data["status"] != "completed":
            return None
        template = " ".join(
            part["text"]
            for message in data["output"] if message["type"] == "message"
            for part in message["content"] if part["type"] == "output_text"
        ).strip()
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None

    literal_text = template.replace(_FEE_ENTRIES, "").replace(_TOTAL, "")
    if (
        not template.isprintable()
        or len(template) > 240
        or template.count(_FEE_ENTRIES) != 1
        or template.count(_TOTAL) != 1
        or "[" in literal_text
        or "]" in literal_text
    ):
        return None
    return template


def build_summary(context) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    template = (_request_template(api_key) if api_key else None) or _FALLBACK_TEMPLATE
    count = context["item_count"]
    entries = f"{count} fee {'entry' if count == 1 else 'entries'}"
    total = f"{context['currency']} {context['total_display']}"
    summary = template.replace(_FEE_ENTRIES, entries).replace(_TOTAL, total)
    if context["is_priority"]:
        summary += " This application is marked as priority."
    return summary
