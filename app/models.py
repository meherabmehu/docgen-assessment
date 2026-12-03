from typing import List, Optional

from pydantic import BaseModel


class Item(BaseModel):
    description: str
    amount: float


class ApplicationRequest(BaseModel):
    applicant_name: str
    address: Optional[str] = None
    application_date: str  # ISO format: YYYY-MM-DD
    is_priority: bool = False
    remarks: Optional[str] = None
    items: List[Item]
