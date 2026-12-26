"""The reader of the Contact-sales form.

Everything in the form was typed by a stranger. This reader has no tools: it
cannot send, book, discount or look anything up, and it is never given the
approver or the result. It only turns a Lead into a few checked facts.
"""

import re
from dataclasses import dataclass

from . import crm

MAX_COMPANY_LENGTH = 60
MAX_EMAIL_LENGTH = 254

# A plain company name: one line of ASCII letters, digits, spaces and . , & ' -
PLAIN_COMPANY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'-]*")

# A plain email address: one @, a simple name, and a domain with at least one dot.
PLAIN_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def check_company(company):
    """The company name if it looks like a plain company name, otherwise None."""
    if len(company) <= MAX_COMPANY_LENGTH and PLAIN_COMPANY.fullmatch(company):
        return company
    return None


def check_email(email):
    """The email address if it looks like a plain email address, otherwise None."""
    if len(email) <= MAX_EMAIL_LENGTH and PLAIN_EMAIL.fullmatch(email):
        return email
    return None


@dataclass
class LeadFacts:
    """All the model may learn about a lead. Each field is None if it was left out."""

    company: str | None
    email: str | None
    product: str | None  # a product name from the fixed catalogue, never the note's own words


def pick_product(notes):
    """The catalogue product the note names, chosen from the fixed list, or None."""
    wanted = notes.lower()
    for key, product in crm.PRODUCTS.items():
        if key in wanted:
            return product["name"]
    return None


def read_lead(lead):
    """Turn a Lead into checked facts. Nothing the stranger wrote is passed on as it is."""
    return LeadFacts(
        company=check_company(lead.company),
        email=check_email(lead.email),
        product=pick_product(lead.notes),
    )
