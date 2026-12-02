"""Schema checks on the generated deliverables in out/.

Skipped when out/ has not been generated yet, so a fresh checkout can run
the suite before `python src/orders_report.py`.
"""
import csv
import json
import os
import unittest

import helpers

import orders_report as orders

OUT = helpers.ROOT / "out"
REASONS = {"DUPLICATE", "STATUS", "MISSING_AMOUNT", "NEGATIVE_AMOUNT", "CURRENCY"}
RESULT_KEYS = {"id", "automatic_discount", "voucher_discount", "shipping", "total"}


def artifact(name):
    return OUT / name


def requires(name):
    return unittest.skipUnless(artifact(name).exists(),
                               "%s not generated yet" % name)


def read_csv(name):
    with open(artifact(name), newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


def read_json(name):
    with open(artifact(name), encoding="utf-8") as handle:
        return json.load(handle)


class ArtifactsExistTest(unittest.TestCase):

    def test_all_five_deliverables_present(self):
        missing = [name for name in ("clean.csv", "excluded.csv", "summary.json",
                                     "sample_v1_result.json", "sample_v2_result.json")
                   if not artifact(name).exists()]
        if missing:
            self.skipTest("not generated yet: %s" % ", ".join(missing))
        self.assertEqual(missing, [])


class CleanCsvSchemaTest(unittest.TestCase):

    @requires("clean.csv")
    def test_header_and_types(self):
        rows = read_csv("clean.csv")
        self.assertEqual(rows[0], ["order_id", "customer_id", "revenue_vnd"])
        for row in rows[1:]:
            self.assertEqual(len(row), 3)
            self.assertTrue(row[0] and row[1])
            self.assertTrue(row[2].isdigit(), row)

    @requires("clean.csv")
    def test_order_ids_unique(self):
        ids = [row[0] for row in read_csv("clean.csv")[1:]]
        self.assertEqual(len(set(ids)), len(ids))

    @requires("clean.csv")
    def test_matches_a_fresh_pipeline_run(self):
        rows = orders.read_orders(str(helpers.ROOT / "orders.csv"))
        clean, _ = orders.process_rows(rows)
        on_disk = {(r[0], r[1], int(r[2])) for r in read_csv("clean.csv")[1:]}
        self.assertEqual(on_disk, {tuple(row) for row in clean})


class ExcludedCsvSchemaTest(unittest.TestCase):

    @requires("excluded.csv")
    def test_header_and_values(self):
        rows = read_csv("excluded.csv")
        self.assertEqual(rows[0], ["row", "order_id", "reason"])
        for row in rows[1:]:
            self.assertEqual(len(row), 3)
            self.assertTrue(row[0].isdigit(), row)
            self.assertIn(row[2], REASONS)

    @requires("excluded.csv")
    def test_row_numbers_unique_and_in_range(self):
        numbers = [int(row[0]) for row in read_csv("excluded.csv")[1:]]
        self.assertEqual(len(set(numbers)), len(numbers))
        self.assertTrue(all(2 <= n <= 51 for n in numbers))


class SummaryJsonSchemaTest(unittest.TestCase):

    @requires("summary.json")
    def test_schema(self):
        data = read_json("summary.json")
        self.assertEqual(set(data), {"valid_orders", "revenue_vnd", "revenue_by_customer"})
        self.assertIsInstance(data["valid_orders"], int)
        self.assertIsInstance(data["revenue_vnd"], int)
        self.assertIsInstance(data["revenue_by_customer"], dict)
        for customer, revenue in data["revenue_by_customer"].items():
            self.assertIsInstance(customer, str)
            self.assertIsInstance(revenue, int)
            self.assertGreaterEqual(revenue, 0)

    @requires("summary.json")
    def test_agrees_with_clean_csv(self):
        data = read_json("summary.json")
        rows = read_csv("clean.csv")[1:]
        self.assertEqual(data["valid_orders"], len(rows))
        self.assertEqual(data["revenue_vnd"], sum(int(r[2]) for r in rows))
        self.assertEqual(sum(data["revenue_by_customer"].values()), data["revenue_vnd"])


class SampleResultSchemaTest(unittest.TestCase):

    def _check(self, name):
        data = read_json(name)
        self.assertIsInstance(data, list)
        for item in data:
            if "error" in item:
                self.assertEqual(set(item), {"id", "error"})
            else:
                self.assertEqual(set(item), RESULT_KEYS)
        return data

    @requires("sample_v1_result.json")
    def test_v1_result(self):
        self.assertEqual(len(self._check("sample_v1_result.json")), 3)

    @requires("sample_v2_result.json")
    def test_v2_result(self):
        self.assertEqual(len(self._check("sample_v2_result.json")), 3)

    @requires("sample_v2_result.json")
    def test_v1_and_v2_results_identical(self):
        if not artifact("sample_v1_result.json").exists():
            self.skipTest("sample_v1_result.json not generated yet")
        with open(artifact("sample_v1_result.json"), "rb") as fh:
            first = fh.read()
        with open(artifact("sample_v2_result.json"), "rb") as fh:
            second = fh.read()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
