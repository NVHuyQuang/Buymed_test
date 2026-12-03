# B01 - Orders report cleanup and pricing engine (v1 / v2)

Python 3.10.11, standard library only. No third-party packages, no database, no network.

## Layout

```
orders.csv  report.txt  sample_v1.json  sample_v2.json   input files, unchanged
src/orders_report.py    Part 1: clean, audit, reconcile
src/pricing.py          Shared pricing engine for v1 and v2
src/v1.py  src/v2.py    The two CLIs
starter.py              The supplied stub, left untouched and unused; src/v1.py replaces it
tests/                  122 tests (unittest, stdlib)
out/                    Generated deliverables
```

The three Part 1 deliverables are `out/clean.csv`, `out/excluded.csv` and `out/summary.json`.

## How to run

Run every command from the repository root.

Part 1: regenerate `clean.csv`, `excluded.csv`, `summary.json` and print the reconciliation log:

```powershell
python src/orders_report.py
```

v2 pricing engine, reading a file:

```powershell
python src/v2.py sample_v2.json
```

v1 pricing engine, reading a file:

```powershell
python src/v1.py sample_v1.json
```

v1 reading stdin instead (omit the path argument):

```powershell
Get-Content sample_v1.json | python src/v1.py
```

v2 reading stdin:

```powershell
Get-Content sample_v2.json | python src/v2.py
```

Regenerate the two saved result files (writing UTF-8 without a BOM; in Windows PowerShell 5.1, `>` writes UTF-16LE with BOM and `Out-File -Encoding utf8` adds a UTF-8 BOM, both of which fail `json.load(..., encoding="utf-8")` in `tests/test_artifacts.py`):

```powershell
[IO.File]::WriteAllLines("$PWD/out/sample_v1_result.json", (python src/v1.py sample_v1.json))
```

```powershell
[IO.File]::WriteAllLines("$PWD/out/sample_v2_result.json", (python src/v2.py sample_v2.json))
```

The full test suite:

```powershell
python -m unittest discover -v tests
```

## Actual output

### Part 1

```
input          : D:\workspace\B01\B01\orders.csv
output         : D:\workspace\B01\B01\out
data rows      : 50
valid orders   : 20
revenue_vnd    : 10146100
excluded       : 30  {'MISSING_AMOUNT': 1, 'STATUS': 22, 'DUPLICATE': 5, 'NEGATIVE_AMOUNT': 1, 'CURRENCY': 1}
top customer   : C07 (2086100 VND)
draft report   : 22120142  <- naive sum of every amount cell

reconciliation
  1. kept 20 + excluded 30 == 50 data rows   OK
  2. sum(revenue_by_customer) == revenue_vnd == sum(clean) == 10146100   OK
  3. valid_orders == len(clean.csv) == 20, all order_id unique   OK
  4. DUPLICATE 5 == 50 rows - 45 distinct order_id   OK
  5. 30 excluded row numbers, all unique and within 2..51   OK
  6. independent sqlite3 SQL recompute matches the pipeline   OK
  7. revenue_by_customer holds exactly the 7 customers with valid orders   OK
```

`out/summary.json`:

```json
{
  "valid_orders": 20,
  "revenue_vnd": 10146100,
  "revenue_by_customer": {
    "C01": 1780000,
    "C02": 1940000,
    "C03": 1540000,
    "C04": 960000,
    "C05": 860000,
    "C06": 980000,
    "C07": 2086100
  }
}
```

### Pricing engine

`out/sample_v1_result.json`:

```json
[{"id": "S1", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000}, {"id": "S2", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000}, {"id": "S3", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30001}]
```

`out/sample_v2_result.json` is byte-identical to it, because `sample_v2.json` is `sample_v1.json` with `eligible == subtotal` on every record.

Piping the same input through stdin produces byte-identical output to the file-argument form, verified byte-for-byte (`fc.exe /b` in PowerShell) for both v1 and v2.

### Test suite

```
----------------------------------------------------------------------
Ran 122 tests in 1.273s

OK
```

## Part 1 analysis

### What the draft report got wrong

The draft reports 50 rows and 22,120,142 VND. The correct figures are **20 valid orders and 10,146,100 VND**. The draft overstates revenue by 118%.

The figure 22,120,142 is reproduced exactly by `naive_total()` in `src/orders_report.py`, and a test pins that reproduction. It is the plain sum of every non-blank `amount` cell, which means the draft made four separate mistakes at once:

1. **No status filter.** All 50 rows were counted, including 22 PENDING, CANCELLED and REFUNDED orders.
2. **No deduplication.** Five rows are repeats of an `order_id` that appears earlier (rows 18, 23, 29, 44, 47), so those amounts were counted twice.
3. **No currency conversion.** Order O006 is 21 USD and was added as 21 VND instead of 506,100 VND. Order O024 is 200 EUR, an unsupported currency that should have been excluded, and was added as 200 VND.
4. **No validity check on the amount.** Order O018 carries −100 and was added as a negative number; O012 has a blank amount.

The trailing digits of the draft figure are the fingerprint of mistakes 3 and 4: `21 + 21 + 200 − 100 = 142`.

The draft also counts "số dòng = 50" as if every CSV row were an order. After the rules are applied, 30 of those 50 rows are excluded.

### Highest-revenue customer

**C07, with 2,086,100 VND.**

This is worth a second look. C02 is second at 1,940,000 VND, and C07 only leads because its USD order O006 converts to 506,100 VND. Under the draft report's own method (which treated that order as 21 VND), C07 would have ranked *below* C02. The currency bug did not merely inflate a total; it changed which customer the report would have named. A test (`test_c07_only_leads_because_of_usd_conversion`) pins this.

### Can profit be determined?

**No.** The data contains revenue only. Profit needs at least: cost of goods sold per order or per line item, delivery cost, payment and marketplace fees, labour, and allocated overhead. None of that is present. Seven REFUNDED orders are correctly excluded from revenue, but their real cost impact (refunded goods, delivery already paid, processing fees) is invisible here.

### Can the promotion budget be allocated?

**No, and the draft's recommendation should not be acted on.** The draft concludes that the highest-revenue customer is the most profitable and that the entire promotional budget should go to them. Both halves are unsupported:

- Highest revenue does not imply highest margin. A customer buying low-margin items at volume can be less profitable than a smaller customer buying high-margin ones.
- The dataset has 20 valid orders across 7 customers, with no timestamps, so there is no time window, no trend, no repeat-purchase behaviour and no basis for estimating future value.
- Concentrating 100% of a budget on one customer out of seven, on this evidence, is not a data-driven decision.

### Data that would be needed

Unit cost / COGS per line item; order line items; refund amounts and reasons; order timestamps; acquisition channel and its cost; customer first-order date and order frequency; discounts or vouchers actually applied; and a dated FX rate source rather than a single hardcoded rate.

### How the result was checked

Seven invariants run on every execution of `src/orders_report.py` and fail loudly via `assert` if violated. They are also each a separate test in `tests/test_orders.py`.

1. kept + excluded equals the number of data rows.
2. `sum(revenue_by_customer)` equals `revenue_vnd` equals the sum of `clean.csv`.
3. `valid_orders` equals the row count of `clean.csv`, and every `order_id` in it is unique.
4. The `DUPLICATE` count equals total rows minus distinct `order_id` values (5 = 50 − 45).
5. Every excluded row number is unique and lies within 2..51.
6. **An independent recomputation.** `sqlite_summary()` loads the raw cells into in-memory SQLite and expresses deduplication (`MIN(row_num)` per `order_id`), the status filter, the integer check (a pair of `GLOB` patterns) and the FX conversion entirely in SQL. It shares no code with `classify()`. Both paths must produce the same summary dict.
7. `revenue_by_customer` contains exactly the customers that have at least one valid order.

On top of that, the expected numbers are pinned as golden values in the tests, the per-row outcomes are pinned for specific row numbers (4, 5, 48, 50 and the duplicate set), and `tests/test_artifacts.py` re-reads the generated files in `out/` and checks them against the schema and against a fresh pipeline run.

## v1 → v2: what changed

The two versions share one engine, `src/pricing.py`. The entire difference is the **discount basis**:

| | v1 | v2 |
|---|---|---|
| Automatic discount basis | `subtotal` | `eligible` |
| Voucher eligibility basis | `subtotal` | `eligible` |
| 16% combined cap basis | `subtotal` | `eligible` |
| Free shipping threshold | `subtotal` | `subtotal` |
| Payable total | full `subtotal` | full `subtotal` |

`price(subtotal, shipping, voucher, basis)` takes the basis as an argument. `validate_record()` passes `subtotal` for v1 and the validated `eligible` for v2, and additionally requires `eligible` to be an integer in `0 .. subtotal`. `v1.py` and `v2.py` are ten-line wrappers that differ only in the `version=` argument. No rule was copied.

### Parity verification

`tests/test_parity.py` builds 2,000 deterministic records (`SEED = 20261202`), with the first 40 slots pinned to the 20 threshold values so coverage does not depend on the random generator. It then asserts that v1 on each record and v2 on the same record with `eligible = subtotal` produce identical results, both as whole arrays and record by record, and again with `voucher` forced true on all 2,000. The saved `out/sample_v1_result.json` and `out/sample_v2_result.json` are byte-identical for the same reason.

One further test (`test_v2_diverges_when_eligible_is_lower`) proves the parity suite is not passing by accident: a v2 that silently ignored `eligible` would fail it.

### Boundary values covered

| basis | automatic | voucher (flag true) |
|---|---|---|
| 420,000 | 0 (threshold is strictly greater than) | 0 |
| 420,001 | 37,800 (floored, not rounded) | 0 |
| 664,999 | 59,849 | 0 (below the voucher threshold) |
| 665,000 | 59,850 | 46,550 (16% cap trims the voucher) |
| 777,777 | 69,999 | 54,445 |
| 777,778 | 70,000 (cap binds from here) | 54,444 |
| 862,499 | 70,000 | 67,999 (last basis where the cap trims) |
| 862,500 | 70,000 | 68,000 (cap stops binding) |

Free shipping: charged at `subtotal = 929,999`, free at `930,000`, including when a 70,000 automatic discount also applies.

All percentages use integer arithmetic (`value * percent // 100`), so "round down" is exact by construction at every scale and does not depend on IEEE-754 rounding falling the right way. To be fair to the alternative: I scanned 2,000,000 random values across the full `0 .. 1,000,000,000` range and found no case where `int(value * 0.09)` or `int(value * 0.16)` disagreed with the integer form, so float would most likely have worked here too. Integer arithmetic simply removes the question rather than relying on luck.

## Assumptions and limitations

1. **Non-integer amounts count as `MISSING_AMOUNT`.** The specification fixes five reason codes and offers none for a value such as `"1.5"` or `"abc"`. Such a cell is treated as "no usable amount". No such value occurs in `orders.csv`, so this choice is untested by the supplied data. The alternative (a sixth reason code) was rejected because the spec fixes the five. Note that `int()` alone is too permissive in Python (it accepts `"1_000"` and `"+5"`), so the digits are checked explicitly. A leading `-` is accepted, because the row then has to be reported as `NEGATIVE_AMOUNT`; a leading `+` is not, which keeps `_parse_amount()` and the `GLOB` pair in `sqlite_summary()` agreeing on the same set of valid cells. Were they to disagree, cross-check 6 would abort a run that both paths had otherwise completed.
2. **`status` and `currency` are compared case-sensitively**, after stripping surrounding whitespace. Every value in `orders.csv` is already uppercase, so this choice is also untested by the supplied data.
3. **Duplicates keep the first occurrence in file order.** The spec states the duplicate rows are identical, so no conflict arises here. The code does not attempt to merge or compare differing duplicates.
4. **A row with the wrong column count raises `ValueError`** rather than being assigned a reason code. No such row exists in `orders.csv`. Failing loudly was preferred to guessing.
5. **A record with a missing or non-string `id` in the pricing input** still receives a result; the `id` is echoed back exactly as given, and becomes `null` when absent. The spec states ids are unique strings but defines no error code for a violation. Duplicate ids are passed through, not merged.
6. **The FX rate 24,100 VND per USD is hardcoded**, with no date and no source, as the spec gives it. Real reporting would need a dated rate table. The conversion is an exact integer multiplication, so no rounding policy is needed.
7. **`orders.csv` has no dates**, so "revenue" has no period attached. No trend, seasonality or growth claim can be made from it.

Further limitations: `out/` is regenerated by `python src/orders_report.py` and is not required for the tests to pass; `tests/test_artifacts.py` skips cleanly when the files are absent. Input files are read as UTF-8 with an optional BOM; `orders.csv` uses CRLF line endings and is read through the `csv` module with `newline=""`, never by splitting on `\n`. A blank line in the input is not an order and is not counted as a data row, but it still consumes a line number, so the `row` values in `excluded.csv` stay equal to the physical line numbers a text editor shows (`data_rows()` in `src/orders_report.py` owns that rule). `orders.csv` contains no blank line, so this is exercised only by the tests. A run in which no row at all survives the rules is also handled: the three output files are still written, empty, and the console prints `top customer   : -  (no valid orders)`.

## AI usage

Claude (Claude Code) was used throughout, in three stages:

1. **Planning.** I asked it to read the specification and produce an implementation plan before any code: directory layout, the exclusion-priority pipeline, the CSV edge cases, the v1/v2 parameterisation, every boundary value, the test inventory, and a list of points where the spec is genuinely ambiguous. I reviewed and approved that plan, including the seven assumptions above, before anything was written.
2. **Tests first.** The work was done test-first. Stub modules with the public signatures were created, the full test suite was written against those signatures, and the suite was run to confirm a clean Red state (105 tests, 0 passing, every failure tracing to `NotImplementedError`) before any implementation existed. I reviewed the test coverage at that point.
3. **Implementation.** The modules were then implemented against the frozen tests. No test was modified to make the implementation pass.

The ground-truth numbers (20 valid orders, 10,146,100 VND, the per-customer totals, the reproduction of 22,120,142) were first computed with a throwaway script and then pinned as golden values in the tests. Because the same tool wrote both that script and the implementation, a shared misreading of the spec would not be caught by agreement between them, which is exactly why the independent `sqlite3` SQL recomputation in check 6 exists, and why every boundary value in the table above was cross-checked against the specification arithmetic separately.

I can explain any part of this codebase in a follow-up discussion.
