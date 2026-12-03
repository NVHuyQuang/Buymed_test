"""Part 1: clean orders.csv, audit the exclusions, rebuild the summary.

Exclusion reasons are checked in this fixed priority order; the first
match wins and no later rule is consulted:

    DUPLICATE -> STATUS -> MISSING_AMOUNT -> NEGATIVE_AMOUNT -> CURRENCY
"""
import csv
import json
import os
import sqlite3
from collections import namedtuple

HEADER = ["order_id", "customer_id", "status", "amount", "currency"]
VALID_STATUS = "COMPLETED"
RATES = {"VND": 1, "USD": 24_100}

REASON_DUPLICATE = "DUPLICATE"
REASON_STATUS = "STATUS"
REASON_MISSING_AMOUNT = "MISSING_AMOUNT"
REASON_NEGATIVE_AMOUNT = "NEGATIVE_AMOUNT"
REASON_CURRENCY = "CURRENCY"

CleanRow = namedtuple("CleanRow", "order_id customer_id revenue_vnd")
ExcludedRow = namedtuple("ExcludedRow", "row order_id reason")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_INPUT = os.path.join(ROOT, "orders.csv")
DEFAULT_OUT_DIR = os.path.join(ROOT, "out")


def read_orders(path):
    """Read the CSV as a list of raw field lists, header included.

    Handles a UTF-8 BOM and CRLF line endings. Blank lines are kept as
    empty lists so that a row's position still matches its physical line
    in the file; data_rows() is what skips them.
    """
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.reader(handle))


def data_rows(rows):
    """Return [(line_number, fields)] for every non-blank data row.

    The header is line 1, so the first data row is line 2. A blank line
    is skipped but still consumes a line number, so the numbers written
    to excluded.csv are the ones a text editor shows.
    """
    return [(number, fields)
            for number, fields in enumerate(rows[1:], start=2) if fields]


def _parse_amount(text):
    """Return the integer amount, or None when the cell is not an integer.

    Assumption 1: a blank, whitespace-only or non-integer amount is treated
    as MISSING_AMOUNT, because the spec fixes the five reason codes and
    offers none for "unparseable". int() alone is too permissive here --
    it accepts "1_000" and "+5" -- so the digits are checked explicitly.
    A leading "-" is accepted so that the row can be reported as
    NEGATIVE_AMOUNT; a leading "+" is not, which keeps this function in
    step with the GLOB pair in sqlite_summary().
    """
    if not text:
        return None
    body = text[1:] if text[0] == "-" else text
    if not body.isascii() or not body.isdigit():
        return None
    return int(text)


def classify(row_number, fields, seen):
    """Classify one data row.

    row_number is 1-based with the header counted as row 1.
    `seen` is the set of order_ids met so far; classify adds this row's id
    to it on first sighting, whether or not the row itself is kept. A row
    with a wrong column count raises ValueError.

    Returns (CleanRow, None) or (None, ExcludedRow).
    """
    if len(fields) != len(HEADER):
        raise ValueError(
            "row %d has %d columns, expected %d" % (row_number, len(fields), len(HEADER))
        )

    order_id, customer_id, status, amount, currency = [f.strip() for f in fields]

    if order_id in seen:
        return None, ExcludedRow(row_number, order_id, REASON_DUPLICATE)
    seen.add(order_id)

    if status != VALID_STATUS:
        return None, ExcludedRow(row_number, order_id, REASON_STATUS)

    value = _parse_amount(amount)
    if value is None:
        return None, ExcludedRow(row_number, order_id, REASON_MISSING_AMOUNT)
    if value < 0:
        return None, ExcludedRow(row_number, order_id, REASON_NEGATIVE_AMOUNT)

    if currency not in RATES:
        return None, ExcludedRow(row_number, order_id, REASON_CURRENCY)

    return CleanRow(order_id, customer_id, value * RATES[currency]), None


def process_rows(rows):
    """Run classify over all data rows of `rows` (which includes the header).

    Returns (list[CleanRow], list[ExcludedRow]).
    """
    seen = set()
    clean = []
    excluded = []
    for row_number, fields in data_rows(rows):
        kept, dropped = classify(row_number, fields, seen)
        if kept is not None:
            clean.append(kept)
        else:
            excluded.append(dropped)
    return clean, excluded


def build_summary(clean):
    """Return {valid_orders, revenue_vnd, revenue_by_customer}."""
    by_customer = {}
    for row in clean:
        by_customer[row.customer_id] = by_customer.get(row.customer_id, 0) + row.revenue_vnd
    return {
        "valid_orders": len(clean),
        "revenue_vnd": sum(row.revenue_vnd for row in clean),
        "revenue_by_customer": dict(sorted(by_customer.items())),
    }


def naive_total(rows):
    """Reproduce the draft report's wrong figure.

    Sums every non-blank amount cell: no status filter, no dedup,
    no currency conversion.
    """
    total = 0
    for _, fields in data_rows(rows):
        value = _parse_amount(fields[3].strip())
        if value is not None:
            total += value
    return total


def sqlite_summary(rows):
    """Independent recomputation of build_summary via sqlite3 SQL.

    Deliberately shares no code with classify(): dedup, filtering and the
    FX conversion are all expressed in SQL over the raw cells.
    """
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE raw ("
        " row_num INTEGER, order_id TEXT, customer_id TEXT,"
        " status TEXT, amount TEXT, currency TEXT)"
    )
    connection.executemany(
        "INSERT INTO raw VALUES (?, ?, ?, ?, ?, ?)",
        [
            (row_number,) + tuple(f.strip() for f in fields)
            for row_number, fields in data_rows(rows)
        ],
    )

    # A row survives only if it is the FIRST occurrence of its order_id,
    # is COMPLETED, holds a non-negative integer amount (the GLOB pair
    # rejects blank, signed and non-numeric cells alike) and uses a
    # supported currency.
    query = """
        WITH first_seen AS (
            SELECT order_id, MIN(row_num) AS row_num FROM raw GROUP BY order_id
        ),
        kept AS (
            SELECT raw.* FROM raw JOIN first_seen USING (order_id, row_num)
        ),
        valid AS (
            SELECT customer_id,
                   CAST(amount AS INTEGER)
                     * CASE currency WHEN 'USD' THEN 24100 ELSE 1 END AS revenue
            FROM kept
            WHERE status = 'COMPLETED'
              AND amount GLOB '[0-9]*'
              AND NOT amount GLOB '*[^0-9]*'
              AND currency IN ('VND', 'USD')
        )
        SELECT customer_id, COUNT(*), SUM(revenue) FROM valid GROUP BY customer_id
    """
    by_customer = {}
    valid_orders = 0
    for customer_id, count, revenue in connection.execute(query):
        by_customer[customer_id] = revenue
        valid_orders += count
    connection.close()

    return {
        "valid_orders": valid_orders,
        "revenue_vnd": sum(by_customer.values()),
        "revenue_by_customer": dict(sorted(by_customer.items())),
    }


def reconcile(rows, clean, excluded, summary):
    """Run every cross-check. Returns a list of human-readable check lines.

    Raises AssertionError if any invariant fails.
    """
    lines = []
    data = data_rows(rows)
    row_count = len(data)

    assert len(clean) + len(excluded) == row_count, "kept + excluded != data rows"
    lines.append("1. kept %d + excluded %d == %d data rows   OK"
                 % (len(clean), len(excluded), row_count))

    customer_total = sum(summary["revenue_by_customer"].values())
    clean_total = sum(row.revenue_vnd for row in clean)
    assert customer_total == summary["revenue_vnd"] == clean_total, "revenue totals disagree"
    lines.append("2. sum(revenue_by_customer) == revenue_vnd == sum(clean) == %d   OK"
                 % clean_total)

    ids = [row.order_id for row in clean]
    assert summary["valid_orders"] == len(clean), "valid_orders != len(clean)"
    assert len(set(ids)) == len(ids), "duplicate order_id in clean.csv"
    lines.append("3. valid_orders == len(clean.csv) == %d, all order_id unique   OK"
                 % len(clean))

    distinct = len({fields[0].strip() for _, fields in data})
    duplicates = sum(1 for row in excluded if row.reason == REASON_DUPLICATE)
    assert duplicates == row_count - distinct, "DUPLICATE count != rows - distinct ids"
    lines.append("4. DUPLICATE %d == %d rows - %d distinct order_id   OK"
                 % (duplicates, row_count, distinct))

    excluded_rows = [row.row for row in excluded]
    assert len(set(excluded_rows)) == len(excluded_rows), "a row number is listed twice"
    last_line = len(rows)
    assert all(2 <= number <= last_line for number in excluded_rows), "row number out of range"
    lines.append("5. %d excluded row numbers, all unique and within 2..%d   OK"
                 % (len(excluded_rows), last_line))

    independent = sqlite_summary(rows)
    assert independent == summary, "sqlite recompute disagrees with the pipeline"
    lines.append("6. independent sqlite3 SQL recompute matches the pipeline   OK")

    valid_customers = {row.customer_id for row in clean}
    assert set(summary["revenue_by_customer"]) == valid_customers, "customer set mismatch"
    lines.append("7. revenue_by_customer holds exactly the %d customers with valid orders   OK"
                 % len(valid_customers))

    return lines


def write_outputs(out_dir, clean, excluded, summary):
    """Write clean.csv, excluded.csv and summary.json into out_dir."""
    os.makedirs(out_dir, exist_ok=True)

    with open(os.path.join(out_dir, "clean.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["order_id", "customer_id", "revenue_vnd"])
        writer.writerows(clean)

    with open(os.path.join(out_dir, "excluded.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["row", "order_id", "reason"])
        writer.writerows(excluded)

    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def main(argv):
    path = argv[0] if argv else DEFAULT_INPUT
    out_dir = argv[1] if len(argv) > 1 else DEFAULT_OUT_DIR

    rows = read_orders(path)
    clean, excluded = process_rows(rows)
    summary = build_summary(clean)
    write_outputs(out_dir, clean, excluded, summary)

    reasons = {}
    for row in excluded:
        reasons[row.reason] = reasons.get(row.reason, 0) + 1
    by_customer = summary["revenue_by_customer"]
    top_customer = max(by_customer.items(), key=lambda kv: kv[1]) if by_customer else None

    print("input          : %s" % path)
    print("output         : %s" % out_dir)
    print("data rows      : %d" % len(data_rows(rows)))
    print("valid orders   : %d" % summary["valid_orders"])
    print("revenue_vnd    : %d" % summary["revenue_vnd"])
    print("excluded       : %d  %s" % (len(excluded), reasons))
    if top_customer is None:
        print("top customer   : -  (no valid orders)")
    else:
        print("top customer   : %s (%d VND)" % top_customer)
    print("draft report   : %d  <- naive sum of every amount cell" % naive_total(rows))
    print()
    print("reconciliation")
    for line in reconcile(rows, clean, excluded, summary):
        print("  " + line)
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
