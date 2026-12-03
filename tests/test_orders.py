"""Part 1 tests: classification priority, CSV edge cases, reconciliation, golden numbers."""
import collections
import contextlib
import csv
import io
import json
import os
import tempfile
import unittest

import helpers  # noqa: F401  (puts src/ on sys.path)

import orders_report as orders

ORDERS_CSV = str(helpers.ROOT / "orders.csv")

# Ground truth, measured from orders.csv.
GOLDEN_VALID_ORDERS = 20
GOLDEN_REVENUE_VND = 10_146_100
GOLDEN_BY_CUSTOMER = {
    "C01": 1_780_000,
    "C02": 1_940_000,
    "C03": 1_540_000,
    "C04": 960_000,
    "C05": 860_000,
    "C06": 980_000,
    "C07": 2_086_100,
}
GOLDEN_REASON_COUNTS = {
    "STATUS": 22,
    "DUPLICATE": 5,
    "MISSING_AMOUNT": 1,
    "NEGATIVE_AMOUNT": 1,
    "CURRENCY": 1,
}
GOLDEN_DATA_ROWS = 50
GOLDEN_DISTINCT_IDS = 45
REPORT_NAIVE_TOTAL = 22_120_142


def fields(order_id="O001", customer_id="C01", status="COMPLETED",
           amount="1000", currency="VND"):
    return [order_id, customer_id, status, amount, currency]


class ClassifyPriorityTest(unittest.TestCase):
    """The first matching rule wins; later rules are never consulted."""

    def test_duplicate_beats_status(self):
        _, bad = orders.classify(9, fields(status="PENDING"), {"O001"})
        self.assertEqual(bad.reason, "DUPLICATE")

    def test_duplicate_beats_missing_amount(self):
        _, bad = orders.classify(9, fields(amount=""), {"O001"})
        self.assertEqual(bad.reason, "DUPLICATE")

    def test_duplicate_beats_currency(self):
        _, bad = orders.classify(9, fields(currency="EUR"), {"O001"})
        self.assertEqual(bad.reason, "DUPLICATE")

    def test_status_beats_missing_amount(self):
        _, bad = orders.classify(9, fields(status="REFUNDED", amount=""), set())
        self.assertEqual(bad.reason, "STATUS")

    def test_status_beats_negative_amount(self):
        _, bad = orders.classify(9, fields(status="CANCELLED", amount="-5"), set())
        self.assertEqual(bad.reason, "STATUS")

    def test_missing_amount_beats_currency(self):
        _, bad = orders.classify(9, fields(amount="", currency="EUR"), set())
        self.assertEqual(bad.reason, "MISSING_AMOUNT")

    def test_negative_amount_beats_currency(self):
        _, bad = orders.classify(9, fields(amount="-5", currency="EUR"), set())
        self.assertEqual(bad.reason, "NEGATIVE_AMOUNT")


class ClassifyRulesTest(unittest.TestCase):

    def test_zero_amount_is_valid(self):
        good, bad = orders.classify(17, fields(amount="0"), set())
        self.assertIsNone(bad)
        self.assertEqual(good.revenue_vnd, 0)

    def test_negative_amount_excluded(self):
        _, bad = orders.classify(48, fields(amount="-100"), set())
        self.assertEqual(bad.reason, "NEGATIVE_AMOUNT")

    def test_blank_amount_excluded(self):
        _, bad = orders.classify(4, fields(amount=""), set())
        self.assertEqual(bad.reason, "MISSING_AMOUNT")

    def test_whitespace_only_amount_excluded(self):
        _, bad = orders.classify(4, fields(amount="   "), set())
        self.assertEqual(bad.reason, "MISSING_AMOUNT")

    def test_non_integer_amount_is_missing_amount(self):
        """Documented assumption 1: no sixth reason code exists for this."""
        for bad_amount in ("1.5", "abc", "1e3", "1,000"):
            with self.subTest(amount=bad_amount):
                _, bad = orders.classify(4, fields(amount=bad_amount), set())
                self.assertEqual(bad.reason, "MISSING_AMOUNT")

    def test_unsupported_currency_excluded(self):
        _, bad = orders.classify(50, fields(amount="200", currency="EUR"), set())
        self.assertEqual(bad.reason, "CURRENCY")

    def test_usd_converted_at_24100(self):
        good, _ = orders.classify(22, fields(amount="21", currency="USD"), set())
        self.assertEqual(good.revenue_vnd, 506_100)

    def test_vnd_not_converted(self):
        good, _ = orders.classify(2, fields(amount="540000"), set())
        self.assertEqual(good.revenue_vnd, 540_000)

    def test_surrounding_whitespace_stripped(self):
        good, _ = orders.classify(2, [" O038 ", " C04 ", " COMPLETED ",
                                      " 540000 ", " VND "], set())
        self.assertEqual(good, orders.CleanRow("O038", "C04", 540_000))

    def test_excluded_row_still_registers_its_id(self):
        """O012 row 4 is MISSING_AMOUNT; its twin at row 18 is still DUPLICATE."""
        seen = set()
        _, first = orders.classify(4, fields("O012", "C06", "COMPLETED", "", "VND"), seen)
        self.assertEqual(first.reason, "MISSING_AMOUNT")
        _, second = orders.classify(18, fields("O012", "C06", "COMPLETED", "", "VND"), seen)
        self.assertEqual(second.reason, "DUPLICATE")

    def test_valid_row_registers_its_id(self):
        seen = set()
        orders.classify(17, fields("O030", "C03", "COMPLETED", "0", "VND"), seen)
        _, second = orders.classify(23, fields("O030", "C03", "COMPLETED", "0", "VND"), seen)
        self.assertEqual(second.reason, "DUPLICATE")

    def test_excluded_row_carries_row_number_and_id(self):
        _, bad = orders.classify(48, fields("O018", "C05", "COMPLETED", "-100", "VND"), set())
        self.assertEqual((bad.row, bad.order_id), (48, "O018"))

    def test_wrong_column_count_raises(self):
        """Documented assumption 4: fail loudly rather than invent a reason code."""
        with self.assertRaises(ValueError):
            orders.classify(2, ["O001", "C01", "COMPLETED"], set())


class ReadOrdersTest(unittest.TestCase):

    def _write(self, data_bytes):
        handle, path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(handle, "wb") as fh:
            fh.write(data_bytes)
        self.addCleanup(os.unlink, path)
        return path

    def test_reads_crlf(self):
        path = self._write(b"order_id,customer_id,status,amount,currency\r\n"
                           b"O001,C01,COMPLETED,100,VND\r\n")
        rows = orders.read_orders(path)
        self.assertEqual(rows[0], orders.HEADER)
        self.assertEqual(rows[1], ["O001", "C01", "COMPLETED", "100", "VND"])

    def test_strips_bom(self):
        path = self._write(b"\xef\xbb\xbforder_id,customer_id,status,amount,currency\r\n"
                           b"O001,C01,COMPLETED,100,VND\r\n")
        rows = orders.read_orders(path)
        self.assertEqual(rows[0][0], "order_id")

    def test_real_file_has_header_plus_50_rows(self):
        rows = orders.read_orders(ORDERS_CSV)
        self.assertEqual(rows[0], orders.HEADER)
        self.assertEqual(len(rows) - 1, GOLDEN_DATA_ROWS)


class RowNumberingTest(unittest.TestCase):
    """Header is row 1, so the first data row is row 2."""

    def setUp(self):
        self.rows = orders.read_orders(ORDERS_CSV)
        self.clean, self.excluded = orders.process_rows(self.rows)

    def test_row_numbers_span_2_to_51(self):
        self.assertEqual(len(self.clean) + len(self.excluded), GOLDEN_DATA_ROWS)
        self.assertTrue(all(2 <= e.row <= 51 for e in self.excluded))

    def test_known_row_numbers(self):
        by_row = {e.row: (e.order_id, e.reason) for e in self.excluded}
        self.assertEqual(by_row[4], ("O012", "MISSING_AMOUNT"))
        self.assertEqual(by_row[5], ("O021", "STATUS"))
        self.assertEqual(by_row[48], ("O018", "NEGATIVE_AMOUNT"))
        self.assertEqual(by_row[50], ("O024", "CURRENCY"))

    def test_all_duplicate_rows(self):
        dupes = sorted(e.row for e in self.excluded if e.reason == "DUPLICATE")
        self.assertEqual(dupes, [18, 23, 29, 44, 47])


class GoldenTest(unittest.TestCase):
    """Pinned ground truth for orders.csv."""

    def setUp(self):
        self.rows = orders.read_orders(ORDERS_CSV)
        self.clean, self.excluded = orders.process_rows(self.rows)
        self.summary = orders.build_summary(self.clean)

    def test_valid_orders(self):
        self.assertEqual(self.summary["valid_orders"], GOLDEN_VALID_ORDERS)

    def test_revenue(self):
        self.assertEqual(self.summary["revenue_vnd"], GOLDEN_REVENUE_VND)

    def test_revenue_by_customer(self):
        self.assertEqual(self.summary["revenue_by_customer"], GOLDEN_BY_CUSTOMER)

    def test_reason_counts(self):
        counts = collections.Counter(e.reason for e in self.excluded)
        self.assertEqual(dict(counts), GOLDEN_REASON_COUNTS)

    def test_top_customer_is_c07(self):
        top = max(self.summary["revenue_by_customer"].items(), key=lambda kv: kv[1])
        self.assertEqual(top, ("C07", 2_086_100))

    def test_c07_only_leads_because_of_usd_conversion(self):
        """Without the 21 USD order, C02 would lead. The bug changes the answer."""
        by_customer = self.summary["revenue_by_customer"]
        self.assertGreater(by_customer["C02"], by_customer["C07"] - 506_100)

    def test_zero_revenue_order_is_kept(self):
        o030 = [c for c in self.clean if c.order_id == "O030"]
        self.assertEqual(o030, [orders.CleanRow("O030", "C03", 0)])

    def test_naive_total_reproduces_the_draft_report(self):
        self.assertEqual(orders.naive_total(self.rows), REPORT_NAIVE_TOTAL)


class ReconciliationTest(unittest.TestCase):
    """The seven cross-checks from the plan."""

    def setUp(self):
        self.rows = orders.read_orders(ORDERS_CSV)
        self.clean, self.excluded = orders.process_rows(self.rows)
        self.summary = orders.build_summary(self.clean)

    def test_1_clean_plus_excluded_equals_data_rows(self):
        self.assertEqual(len(self.clean) + len(self.excluded), len(self.rows) - 1)

    def test_2_customer_totals_sum_to_revenue(self):
        self.assertEqual(sum(self.summary["revenue_by_customer"].values()),
                         self.summary["revenue_vnd"])
        self.assertEqual(sum(c.revenue_vnd for c in self.clean),
                         self.summary["revenue_vnd"])

    def test_3_valid_orders_matches_clean_and_ids_unique(self):
        ids = [c.order_id for c in self.clean]
        self.assertEqual(self.summary["valid_orders"], len(self.clean))
        self.assertEqual(len(set(ids)), len(ids))

    def test_4_duplicate_count_equals_rows_minus_distinct_ids(self):
        distinct = len({r[0].strip() for r in self.rows[1:]})
        dupes = sum(1 for e in self.excluded if e.reason == "DUPLICATE")
        self.assertEqual(distinct, GOLDEN_DISTINCT_IDS)
        self.assertEqual(dupes, len(self.rows) - 1 - distinct)

    def test_5_every_row_number_used_exactly_once(self):
        excluded_rows = [e.row for e in self.excluded]
        self.assertEqual(len(excluded_rows), len(set(excluded_rows)))
        self.assertEqual(len(set(excluded_rows)) + len(self.clean), GOLDEN_DATA_ROWS)

    def test_6_sqlite_recompute_agrees(self):
        self.assertEqual(orders.sqlite_summary(self.rows), self.summary)

    def test_7_only_customers_with_valid_orders_appear(self):
        valid_customers = {c.customer_id for c in self.clean}
        self.assertEqual(set(self.summary["revenue_by_customer"]), valid_customers)

    def test_reconcile_returns_check_lines(self):
        lines = orders.reconcile(self.rows, self.clean, self.excluded, self.summary)
        self.assertTrue(lines)
        self.assertTrue(all(isinstance(line, str) for line in lines))

    def test_reconcile_raises_on_tampered_summary(self):
        broken = dict(self.summary, revenue_vnd=self.summary["revenue_vnd"] + 1)
        with self.assertRaises(AssertionError):
            orders.reconcile(self.rows, self.clean, self.excluded, broken)


class WriteOutputsTest(unittest.TestCase):

    def setUp(self):
        rows = orders.read_orders(ORDERS_CSV)
        self.clean, self.excluded = orders.process_rows(rows)
        self.summary = orders.build_summary(self.clean)
        self.out = tempfile.mkdtemp()

    def _read_csv(self, name):
        with open(os.path.join(self.out, name), newline="", encoding="utf-8") as fh:
            return list(csv.reader(fh))

    def test_clean_csv(self):
        orders.write_outputs(self.out, self.clean, self.excluded, self.summary)
        rows = self._read_csv("clean.csv")
        self.assertEqual(rows[0], ["order_id", "customer_id", "revenue_vnd"])
        self.assertEqual(len(rows) - 1, GOLDEN_VALID_ORDERS)

    def test_excluded_csv(self):
        orders.write_outputs(self.out, self.clean, self.excluded, self.summary)
        rows = self._read_csv("excluded.csv")
        self.assertEqual(rows[0], ["row", "order_id", "reason"])
        self.assertEqual(len(rows) - 1, GOLDEN_DATA_ROWS - GOLDEN_VALID_ORDERS)
        self.assertTrue(all(r[2] in GOLDEN_REASON_COUNTS for r in rows[1:]))

    def test_summary_json(self):
        orders.write_outputs(self.out, self.clean, self.excluded, self.summary)
        with open(os.path.join(self.out, "summary.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(set(data), {"valid_orders", "revenue_vnd", "revenue_by_customer"})
        self.assertEqual(data["revenue_vnd"], GOLDEN_REVENUE_VND)


class EdgeInputTest(unittest.TestCase):
    """Inputs that orders.csv does not contain, but the rules still cover."""

    CRLF = "\r\n"

    def _write(self, *data_lines):
        """Write a CRLF CSV: the real header, then these lines verbatim."""
        handle, path = tempfile.mkstemp(suffix=".csv")
        text = self.CRLF.join([",".join(orders.HEADER)] + list(data_lines)) + self.CRLF
        with os.fdopen(handle, "w", newline="", encoding="utf-8") as fh:
            fh.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def test_blank_line_does_not_shift_later_row_numbers(self):
        path = self._write("O001,C01,COMPLETED,100,VND",
                           "",
                           "O002,C01,PENDING,100,VND")
        rows = orders.read_orders(path)
        clean, excluded = orders.process_rows(rows)
        self.assertEqual(len(clean), 1)
        # O002 sits on physical line 4 of the file, not line 3.
        self.assertEqual([(e.row, e.order_id) for e in excluded], [(4, "O002")])

    def test_blank_line_is_not_counted_as_a_data_row(self):
        path = self._write("O001,C01,COMPLETED,100,VND",
                           "",
                           "O002,C01,PENDING,100,VND")
        rows = orders.read_orders(path)
        clean, excluded = orders.process_rows(rows)
        summary = orders.build_summary(clean)
        self.assertEqual(len(orders.data_rows(rows)), 2)
        orders.reconcile(rows, clean, excluded, summary)  # must not raise

    def test_plus_signed_amount_is_missing_amount(self):
        path = self._write("O001,C01,COMPLETED,+10,VND")
        rows = orders.read_orders(path)
        clean, excluded = orders.process_rows(rows)
        self.assertEqual(clean, [])
        self.assertEqual(excluded[0].reason, "MISSING_AMOUNT")

    def test_plus_signed_amount_keeps_both_engines_in_step(self):
        path = self._write("O001,C01,COMPLETED,+10,VND")
        rows = orders.read_orders(path)
        clean, excluded = orders.process_rows(rows)
        summary = orders.build_summary(clean)
        self.assertEqual(orders.sqlite_summary(rows), summary)
        orders.reconcile(rows, clean, excluded, summary)  # must not raise

    def test_negative_amount_still_parses_as_negative(self):
        path = self._write("O001,C01,COMPLETED,-10,VND")
        _, excluded = orders.process_rows(orders.read_orders(path))
        self.assertEqual(excluded[0].reason, "NEGATIVE_AMOUNT")

    def test_main_survives_a_file_with_no_valid_orders(self):
        path = self._write("O001,C01,PENDING,100,VND")
        out = tempfile.mkdtemp()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(orders.main([path, out]), 0)
        self.assertIn("no valid orders", buffer.getvalue())
        with open(os.path.join(out, "summary.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["valid_orders"], 0)


if __name__ == "__main__":
    unittest.main()
