"""Pricing engine shared by v1 and v2.

v1 and v2 differ in exactly one thing: the discount *basis*.
  v1 -> basis = subtotal
  v2 -> basis = eligible (a separate, validated input field)

Free shipping and the payable total always use the full `subtotal`,
in both versions.

All money arithmetic is integer arithmetic. Percentages are applied as
`value * percent // 100` so that "round down" is exact by construction at
every scale, rather than depending on IEEE-754 rounding.
"""
import json

MIN_AMOUNT = 0
MAX_AMOUNT = 1_000_000_000

AUTO_THRESHOLD = 420_000          # strictly greater than
AUTO_RATE_PERCENT = 9
AUTO_CAP = 70_000

FREE_SHIP_THRESHOLD = 930_000     # greater than or equal, on subtotal

VOUCHER_THRESHOLD = 665_000       # greater than or equal, on basis
VOUCHER_CAP = 68_000
COMBINED_CAP_PERCENT = 16

ERROR_INVALID_INPUT = "INVALID_INPUT"


class InvalidInput(Exception):
    """Raised by validate_record for any record-level validation failure."""


def is_valid_int(value):
    """True only for a real int in [MIN_AMOUNT, MAX_AMOUNT].

    Rejects bool (bool is a subclass of int in Python), float, str, None.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return MIN_AMOUNT <= value <= MAX_AMOUNT


def validate_record(record, version):
    """Validate one input record.

    version is 1 or 2. Returns (subtotal, shipping, voucher, basis).
    Raises InvalidInput on any violation. Unknown extra fields are ignored.
    """
    if not isinstance(record, dict):
        raise InvalidInput("record is not an object")

    subtotal = record.get("subtotal")
    if not is_valid_int(subtotal):
        raise InvalidInput("subtotal")

    shipping = record.get("shipping")
    if not is_valid_int(shipping):
        raise InvalidInput("shipping")

    voucher = record.get("voucher")
    if not isinstance(voucher, bool):
        raise InvalidInput("voucher")

    if version == 1:
        return subtotal, shipping, voucher, subtotal

    eligible = record.get("eligible")
    if not is_valid_int(eligible) or eligible > subtotal:
        raise InvalidInput("eligible")
    return subtotal, shipping, voucher, eligible


def price(subtotal, shipping, voucher, basis):
    """Core calculation on already-validated integers.

    Returns dict: automatic_discount, voucher_discount, shipping, total.
    """
    if basis > AUTO_THRESHOLD:
        automatic = min(basis * AUTO_RATE_PERCENT // 100, AUTO_CAP)
    else:
        automatic = 0

    # Free shipping is decided on the full subtotal, before any discount.
    charged_shipping = 0 if subtotal >= FREE_SHIP_THRESHOLD else shipping

    if voucher and basis >= VOUCHER_THRESHOLD:
        combined_cap = basis * COMBINED_CAP_PERCENT // 100
        # The automatic discount has priority; only the voucher gets trimmed.
        voucher_discount = max(0, min(VOUCHER_CAP, combined_cap - automatic))
    else:
        voucher_discount = 0

    return {
        "automatic_discount": automatic,
        "voucher_discount": voucher_discount,
        "shipping": charged_shipping,
        "total": subtotal - automatic - voucher_discount + charged_shipping,
    }


def solve_record(record, version):
    """One record in, one result dict out.

    Valid   -> {id, automatic_discount, voucher_discount, shipping, total}
    Invalid -> {id, error: "INVALID_INPUT"}
    Never raises; the id is echoed back as given (None when absent).
    """
    record_id = record.get("id") if isinstance(record, dict) else None
    try:
        subtotal, shipping, voucher, basis = validate_record(record, version)
    except InvalidInput:
        return {"id": record_id, "error": ERROR_INVALID_INPUT}

    result = {"id": record_id}
    result.update(price(subtotal, shipping, voucher, basis))
    return result


def solve_all(records, version):
    """Map solve_record over a list. One bad record never stops the rest."""
    return [solve_record(record, version) for record in records]


def run_cli(argv, stdin, version):
    """Read a JSON array from argv[0] (a file path) or from stdin.

    Returns the JSON text of the result array.
    """
    if argv:
        with open(argv[0], encoding="utf-8") as handle:
            records = json.load(handle)
    else:
        records = json.load(stdin)

    if not isinstance(records, list):
        raise ValueError("input must be a JSON array")

    return json.dumps(solve_all(records, version), ensure_ascii=False)
