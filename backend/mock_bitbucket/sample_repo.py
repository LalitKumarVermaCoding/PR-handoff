"""Sample repository snapshots for the mock Bitbucket server.

BASE   = common ancestor
TARGET = `main` today (moved on after the PR branch was cut)
PR     = `feature/PAY-311-refunds` head
"""

BASE = {
    "src/payments/service.py": '''import logging

from .validators import validate_card

log = logging.getLogger(__name__)

MAX_RETRIES = 3


class PaymentService:
    def __init__(self, gateway):
        self.gateway = gateway

    def charge(self, card, amount):
        validate_card(card)
        for attempt in range(MAX_RETRIES):
            try:
                return self.gateway.charge(card, amount)
            except TimeoutError:
                log.warning("charge timeout, attempt %s", attempt)
        raise RuntimeError("charge failed")
''',
    "src/payments/validators.py": '''import re

CARD_RE = re.compile(r"^\\d{12,19}$")


def validate_card(card):
    if not CARD_RE.match(card["number"]):
        raise ValueError("bad card number")
    return True
''',
    "src/payments/legacy_export.py": '''import csv


def export_csv(rows, path):
    with open(path, "w") as fh:
        writer = csv.writer(fh)
        for row in rows:
            writer.writerow(row)
''',
    "config/app.yaml": '''service: payments
gateway:
  url: https://gateway.internal
  timeout_seconds: 30
features:
  refunds: false
''',
    "docs/setup.md": '''# Setup

Run `make install` then `make run`.
''',
}

TARGET = dict(BASE)
TARGET["src/payments/service.py"] = BASE["src/payments/service.py"].replace(
    "MAX_RETRIES = 3", "MAX_RETRIES = 5  # raised after INC-1042"
)
TARGET["config/app.yaml"] = BASE["config/app.yaml"].replace("timeout_seconds: 30", "timeout_seconds: 60")

PR = dict(BASE)
PR["src/payments/service.py"] = '''import logging

from .currency import to_minor_units
from .validators import validate_card

log = logging.getLogger(__name__)

MAX_RETRIES = 4


class PaymentService:
    def __init__(self, gateway):
        self.gateway = gateway

    def charge(self, card, amount, currency="SGD"):
        validate_card(card)
        minor = to_minor_units(amount, currency)
        for attempt in range(MAX_RETRIES):
            try:
                return self.gateway.charge(card, minor, currency)
            except TimeoutError:
                log.warning("charge timeout, attempt %s/%s", attempt + 1, MAX_RETRIES)
        raise RuntimeError("charge failed")

    def refund(self, charge_id, amount, currency="SGD"):
        """Refund part or all of a previous charge."""
        if amount <= 0:
            raise ValueError("refund amount must be positive")
        return self.gateway.refund(charge_id, to_minor_units(amount, currency), currency)
'''
PR["src/payments/validators.py"] = '''import re

CARD_RE = re.compile(r"^\\d{12,19}$")


def luhn_ok(number):
    digits = [int(d) for d in number][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0


def validate_card(card):
    number = card["number"].replace(" ", "")
    if not CARD_RE.match(number) or not luhn_ok(number):
        raise ValueError("invalid card number")
    return True
'''
PR["src/payments/currency.py"] = '''from decimal import Decimal, ROUND_HALF_UP

MINOR_UNITS = {"SGD": 2, "USD": 2, "JPY": 0}


def to_minor_units(amount, currency):
    """Convert 12.34 SGD -> 1234 (integer cents) using banker-safe rounding."""
    exp = MINOR_UNITS.get(currency.upper())
    if exp is None:
        raise ValueError(f"unsupported currency {currency}")
    q = Decimal(str(amount)).quantize(Decimal(1).scaleb(-exp), rounding=ROUND_HALF_UP)
    return int(q.scaleb(exp))
'''
PR["tests/test_currency.py"] = '''import pytest

from payments.currency import to_minor_units


def test_sgd():
    assert to_minor_units(12.34, "SGD") == 1234


def test_jpy_has_no_decimals():
    assert to_minor_units(500, "JPY") == 500


def test_unknown_currency():
    with pytest.raises(ValueError):
        to_minor_units(1, "XXX")
'''
PR["config/app.yaml"] = BASE["config/app.yaml"].replace("timeout_seconds: 30", "timeout_seconds: 45").replace(
    "refunds: false", "refunds: true"
)
del PR["src/payments/legacy_export.py"]
del PR["docs/setup.md"]
PR["docs/getting-started.md"] = '''# Getting started

Run `make install` then `make run`.
Refunds are enabled with `features.refunds: true`.
'''

RENAMES = {"docs/getting-started.md": "docs/setup.md"}  # new -> old

PR_META = {
    "id": 42,
    "version": 3,
    "title": "PAY-311 Add partial refunds and currency-safe amounts",
    "description": "Adds `PaymentService.refund()` so ops can refund part of a charge without the admin console.\n\n"
    "Amounts are now converted to integer minor units before hitting the gateway (fixes rounding on JPY). "
    "Also tightens card validation with a Luhn check and removes the unused CSV exporter.",
    "state": "OPEN",
    "author": "Priya Nair",
    "reviewers": [("Wei Ming Tan", "UNAPPROVED"), ("Arun Kumar", "NEEDS_WORK")],
    "source_branch": "feature/PAY-311-refunds",
    "target_branch": "main",
    "commits": [
        "Remove unused legacy CSV exporter",
        "Add Luhn check to card validation",
        "Convert amounts to minor units; add refund()",
        "Enable refunds flag, bump gateway timeout",
    ],
    "comments": [("Arun Kumar", "Why 45s? Ops asked for 60 in INC-1042.", "config/app.yaml")],
}
