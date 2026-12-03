import copy

from app.services import build_context

BASIC = {
    "applicant_name": "  Fictional Applicant Aster ",
    "address": "Fictional Address basic",
    "application_date": "2026-12-03",
    "is_priority": True,
    "remarks": None,
    "items": [
        {"description": "Application fee", "amount": 1500},
        {"description": "Document verification", "amount": 2500.5},
        {"description": "Courier", "amount": 300},
    ],
}


def test_context_basic_values():
    ctx = build_context(copy.deepcopy(BASIC))
    assert ctx["applicant_name"] == "Fictional Applicant Aster"
    assert ctx["application_date"] == "03/12/2026"
    assert ctx["is_priority"] is True
    assert ctx["item_count"] == 3
    assert ctx["total"] == 4300.5
    assert ctx["total_display"] == "4,300.50"
    assert ctx["items"][1]["amount_display"] == "2,500.50"


def test_context_without_address_does_not_crash():
    data = copy.deepcopy(BASIC)
    data["address"] = None
    ctx = build_context(data)
    assert ctx["address"] == ""


def test_one_applicant_does_not_affect_the_next():
    # Reported by a user: "My document showed remarks that I never wrote."
    first = copy.deepcopy(BASIC)
    first["remarks"] = "Documents verified by Officer A"
    build_context(first)

    second = copy.deepcopy(BASIC)
    second["applicant_name"] = "Fictional Applicant Cedar"
    ctx = build_context(second)
    assert not ctx.get("remarks")
