import re
from datetime import date
from decimal import Decimal
from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator


_INVALID_XML_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")

# SIX ISO 4217 List One, published 2026-09-17. Kept local for offline validation.
_CURRENCY_CODES = frozenset("""
AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BHD BIF BMD BND
BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY
COP COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP
GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD
IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP
LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN
MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN
PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD
SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX
USD USN UYI UYU UYW UZS VED VES VND VUV WST XAD XAF XAG XAU XBA
XBB XBC XBD XCD XCG XDR XOF XPD XPF XPT XSU XTS XUA XXX YER ZAR
ZMW ZWG
""".split())


def _validate_word_text(value: str) -> str:
    if _INVALID_XML_CHARACTERS.search(value):
        raise ValueError("text contains a character that Word document text cannot represent")
    return value


def _strip_required_text(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("text cannot be blank")
    return stripped


def _validate_currency_code(value: str) -> str:
    if value not in _CURRENCY_CODES:
        raise ValueError("currency must be a recognized ISO 4217 code")
    return value


WordText = Annotated[str, AfterValidator(_validate_word_text)]
RequiredText = Annotated[WordText, AfterValidator(_strip_required_text)]
CurrencyCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$"),
    AfterValidator(_validate_currency_code),
]


class Item(BaseModel):
    description: RequiredText
    amount: Decimal = Field(gt=0, allow_inf_nan=False, max_digits=12, decimal_places=2)


class ApplicationRequest(BaseModel):
    applicant_name: RequiredText
    address: Optional[WordText] = None
    application_date: str
    is_priority: bool = False
    remarks: Optional[WordText] = None
    reference_number: Optional[RequiredText] = None
    currency: CurrencyCode = "BDT"
    include_summary: bool = False
    include_pdf: bool = False
    items: List[Item] = Field(min_length=1)

    @field_validator("application_date")
    @classmethod
    def validate_application_date(cls, value: str) -> str:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            raise ValueError("application_date must use YYYY-MM-DD")
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("application_date must be a real calendar date") from exc
        if parsed_date > date.today():
            raise ValueError("application_date cannot be in the future")
        return value

    @field_validator("items")
    @classmethod
    def validate_total_range(cls, items: List[Item]) -> List[Item]:
        if sum(item.amount for item in items) > Decimal("9999999999999.99"):
            raise ValueError("total amount exceeds the supported monetary range")
        return items
