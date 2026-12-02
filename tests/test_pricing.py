"""Part 2 and 3 tests: boundaries, strict typing, error isolation, both CLIs."""
import json
import os
import subprocess
import tempfile
import unittest

import helpers

import pricing

SRC = helpers.SRC
ROOT = helpers.ROOT
V1 = str(SRC / "v1.py")
V2 = str(SRC / "v2.py")

SAMPLE_V1 = str(ROOT / "sample_v1.json")
SAMPLE_V2 = str(ROOT / "sample_v2.json")

# Pinned expected output for both sample files (they are the same cases,
# with sample_v2 adding eligible == subtotal).
SAMPLE_EXPECTED = [
    {"id": "S1", "automatic_discount": 0, "voucher_discount": 0,
     "shipping": 30000, "total": 30000},
    {"id": "S2", "automatic_discount": 0, "voucher_discount": 0,
     "shipping": 30000, "total": 30000},
    {"id": "S3", "automatic_discount": 0, "voucher_discount": 0,
     "shipping": 30000, "total": 30001},
]

NOT_INTS = [True, False, "5", 5.0, 0.0, None, [], {}, -1, 1_000_000_001]


def v1_record(subtotal, shipping=0, voucher=False, **extra):
    record = {"id": "X", "subtotal": subtotal, "shipping": shipping, "voucher": voucher}
    record.update(extra)
    return record


def v2_record(subtotal, eligible, shipping=0, voucher=False, **extra):
    record = v1_record(subtotal, shipping, voucher)
    record["eligible"] = eligible
    record.update(extra)
    return record


class AutomaticDiscountTest(unittest.TestCase):
    """9% of the basis, floored, capped at 70,000, only above 420,000."""

    def test_v1_boundaries(self):
        for subtotal, expected in helpers.AUTO_BOUNDARIES:
            with self.subTest(subtotal=subtotal):
                out = pricing.solve_record(v1_record(subtotal), version=1)
                self.assertEqual(out["automatic_discount"], expected)

    def test_v2_boundaries_on_eligible(self):
        for eligible, expected in helpers.AUTO_BOUNDARIES:
            with self.subTest(eligible=eligible):
                out = pricing.solve_record(v2_record(eligible, eligible), version=2)
                self.assertEqual(out["automatic_discount"], expected)

    def test_v2_uses_eligible_not_subtotal(self):
        """Large subtotal, tiny eligible -> no automatic discount."""
        out = pricing.solve_record(v2_record(1_000_000, 420_000), version=2)
        self.assertEqual(out["automatic_discount"], 0)

    def test_floor_not_round(self):
        """420001 * 0.09 = 37800.09; the cent is dropped, never rounded up."""
        out = pricing.solve_record(v1_record(420_001), version=1)
        self.assertEqual(out["automatic_discount"], 37_800)

    def test_discount_never_applies_to_shipping(self):
        out = pricing.solve_record(v1_record(500_000, shipping=100_000), version=1)
        self.assertEqual(out["automatic_discount"], 45_000)
        self.assertEqual(out["shipping"], 100_000)


class VoucherTest(unittest.TestCase):
    """Only when voucher is true, basis >= 665,000, and within the 16% cap."""

    def test_v1_boundaries(self):
        for subtotal, auto, voucher in helpers.VOUCHER_BOUNDARIES:
            with self.subTest(subtotal=subtotal):
                out = pricing.solve_record(v1_record(subtotal, voucher=True), version=1)
                self.assertEqual(out["automatic_discount"], auto)
                self.assertEqual(out["voucher_discount"], voucher)

    def test_v2_boundaries_on_eligible(self):
        for eligible, auto, voucher in helpers.VOUCHER_BOUNDARIES:
            with self.subTest(eligible=eligible):
                out = pricing.solve_record(
                    v2_record(eligible, eligible, voucher=True), version=2)
                self.assertEqual(out["automatic_discount"], auto)
                self.assertEqual(out["voucher_discount"], voucher)

    def test_zero_when_voucher_flag_false(self):
        out = pricing.solve_record(v1_record(1_000_000, voucher=False), version=1)
        self.assertEqual(out["voucher_discount"], 0)

    def test_zero_just_below_threshold(self):
        out = pricing.solve_record(v1_record(664_999, voucher=True), version=1)
        self.assertEqual(out["voucher_discount"], 0)

    def test_combined_cap_truncates_downward(self):
        """665000: cap 106400, auto 59850, so the voucher is cut to 46550."""
        out = pricing.solve_record(v1_record(665_000, voucher=True), version=1)
        self.assertEqual(out["automatic_discount"] + out["voucher_discount"],
                         665_000 * 16 // 100)

    def test_automatic_discount_has_priority(self):
        """The cap never reduces the automatic discount, only the voucher."""
        for subtotal, auto, _ in helpers.VOUCHER_BOUNDARIES:
            with self.subTest(subtotal=subtotal):
                without = pricing.solve_record(v1_record(subtotal), version=1)
                with_voucher = pricing.solve_record(
                    v1_record(subtotal, voucher=True), version=1)
                self.assertEqual(without["automatic_discount"], auto)
                self.assertEqual(with_voucher["automatic_discount"], auto)

    def test_combined_never_exceeds_cap(self):
        for subtotal in range(600_000, 1_000_001, 7_919):
            with self.subTest(subtotal=subtotal):
                out = pricing.solve_record(v1_record(subtotal, voucher=True), version=1)
                total_discount = out["automatic_discount"] + out["voucher_discount"]
                self.assertLessEqual(total_discount, subtotal * 16 // 100)

    def test_v2_cap_uses_eligible(self):
        out = pricing.solve_record(
            v2_record(10_000_000, 665_000, voucher=True), version=2)
        self.assertEqual(out["voucher_discount"], 46_550)


class FreeShippingTest(unittest.TestCase):
    """Always decided on the full subtotal, before any discount."""

    def test_just_below_threshold_is_charged(self):
        out = pricing.solve_record(v1_record(929_999, shipping=30_000), version=1)
        self.assertEqual(out["shipping"], 30_000)

    def test_at_threshold_is_free(self):
        out = pricing.solve_record(v1_record(930_000, shipping=30_000), version=1)
        self.assertEqual(out["shipping"], 0)

    def test_uses_pre_discount_subtotal(self):
        """930000 earns a 70000 discount and still ships free."""
        out = pricing.solve_record(v1_record(930_000, shipping=30_000), version=1)
        self.assertEqual(out["automatic_discount"], 70_000)
        self.assertEqual(out["shipping"], 0)

    def test_v2_uses_subtotal_not_eligible(self):
        out = pricing.solve_record(
            v2_record(930_000, 0, shipping=30_000), version=2)
        self.assertEqual(out["shipping"], 0)
        self.assertEqual(out["automatic_discount"], 0)

    def test_v2_low_subtotal_high_eligible_still_charged(self):
        out = pricing.solve_record(
            v2_record(929_999, 929_999, shipping=30_000), version=2)
        self.assertEqual(out["shipping"], 30_000)


class TotalTest(unittest.TestCase):

    def test_formula(self):
        out = pricing.solve_record(v1_record(500_000, shipping=30_000), version=1)
        self.assertEqual(out["automatic_discount"], 45_000)
        self.assertEqual(out["total"], 500_000 - 45_000 + 30_000)

    def test_total_uses_charged_shipping(self):
        out = pricing.solve_record(v1_record(930_000, shipping=30_000), version=1)
        self.assertEqual(out["total"], 930_000 - 70_000)

    def test_all_zero(self):
        out = pricing.solve_record(v1_record(0, shipping=0), version=1)
        self.assertEqual(out, {"id": "X", "automatic_discount": 0,
                               "voucher_discount": 0, "shipping": 0, "total": 0})

    def test_v2_total_uses_full_subtotal(self):
        out = pricing.solve_record(
            v2_record(1_000_000, 500_000, shipping=0, voucher=True), version=2)
        expected = 1_000_000 - out["automatic_discount"] - out["voucher_discount"]
        self.assertEqual(out["total"], expected)


class ValidationTest(unittest.TestCase):
    """Strict integers: bool is an int subclass in Python and must be rejected."""

    def test_subtotal_type_matrix(self):
        for value in NOT_INTS:
            with self.subTest(value=repr(value)):
                out = pricing.solve_record(v1_record(value), version=1)
                self.assertEqual(out, {"id": "X", "error": "INVALID_INPUT"})

    def test_shipping_type_matrix(self):
        for value in NOT_INTS:
            with self.subTest(value=repr(value)):
                out = pricing.solve_record(v1_record(1000, shipping=value), version=1)
                self.assertEqual(out, {"id": "X", "error": "INVALID_INPUT"})

    def test_true_is_not_a_valid_subtotal(self):
        out = pricing.solve_record(v1_record(True), version=1)
        self.assertEqual(out["error"], "INVALID_INPUT")

    def test_float_rejected_even_when_whole(self):
        out = pricing.solve_record(v1_record(500000.0), version=1)
        self.assertEqual(out["error"], "INVALID_INPUT")

    def test_range_bounds(self):
        self.assertNotIn("error", pricing.solve_record(v1_record(0), version=1))
        self.assertNotIn("error", pricing.solve_record(
            v1_record(1_000_000_000, shipping=1_000_000_000), version=1))
        self.assertIn("error", pricing.solve_record(v1_record(-1), version=1))
        self.assertIn("error", pricing.solve_record(
            v1_record(1_000_000_001), version=1))

    def test_voucher_must_be_boolean(self):
        for value in [0, 1, "true", "false", None, "", 1.0]:
            with self.subTest(value=repr(value)):
                record = {"id": "X", "subtotal": 1000, "shipping": 0, "voucher": value}
                out = pricing.solve_record(record, version=1)
                self.assertEqual(out["error"], "INVALID_INPUT")

    def test_missing_fields_rejected(self):
        for key in ("subtotal", "shipping", "voucher"):
            with self.subTest(missing=key):
                record = v1_record(1000)
                del record[key]
                out = pricing.solve_record(record, version=1)
                self.assertEqual(out["error"], "INVALID_INPUT")

    def test_non_dict_record_rejected(self):
        for record in [None, 5, "x", []]:
            with self.subTest(record=repr(record)):
                out = pricing.solve_record(record, version=1)
                self.assertEqual(out["error"], "INVALID_INPUT")
                self.assertIsNone(out["id"])

    def test_extra_fields_ignored(self):
        out = pricing.solve_record(
            v1_record(500_000, note="hello", discount=999), version=1)
        self.assertEqual(out["automatic_discount"], 45_000)

    def test_v1_ignores_eligible(self):
        """Assumption: v1 treats eligible as an unknown extra field."""
        out = pricing.solve_record(v1_record(500_000, eligible=0), version=1)
        self.assertEqual(out["automatic_discount"], 45_000)

    def test_v2_requires_eligible(self):
        record = v1_record(500_000)
        out = pricing.solve_record(record, version=2)
        self.assertEqual(out["error"], "INVALID_INPUT")

    def test_v2_eligible_type_matrix(self):
        for value in NOT_INTS:
            with self.subTest(value=repr(value)):
                out = pricing.solve_record(v2_record(1000, value), version=2)
                self.assertEqual(out, {"id": "X", "error": "INVALID_INPUT"})

    def test_v2_eligible_cannot_exceed_subtotal(self):
        self.assertIn("error", pricing.solve_record(v2_record(1000, 1001), version=2))
        self.assertNotIn("error", pricing.solve_record(v2_record(1000, 1000), version=2))
        self.assertNotIn("error", pricing.solve_record(v2_record(1000, 0), version=2))

    def test_v2_bad_subtotal_rejected_before_eligible_comparison(self):
        out = pricing.solve_record(v2_record("1000", 0), version=2)
        self.assertEqual(out["error"], "INVALID_INPUT")

    def test_id_echoed_back_on_error(self):
        record = {"id": "KEEP-ME", "subtotal": -1, "shipping": 0, "voucher": False}
        out = pricing.solve_record(record, version=1)
        self.assertEqual(out, {"id": "KEEP-ME", "error": "INVALID_INPUT"})

    def test_missing_id_becomes_null(self):
        """Documented assumption 5."""
        out = pricing.solve_record({"subtotal": -1, "shipping": 0, "voucher": False},
                                   version=1)
        self.assertEqual(out, {"id": None, "error": "INVALID_INPUT"})


class ErrorIsolationTest(unittest.TestCase):

    def test_one_bad_record_does_not_stop_the_array(self):
        records = [
            v1_record(500_000),
            {"id": "BAD", "subtotal": "nope", "shipping": 0, "voucher": False},
            v1_record(1_000),
        ]
        records[0]["id"] = "A"
        records[2]["id"] = "C"
        out = pricing.solve_all(records, version=1)
        self.assertEqual([r["id"] for r in out], ["A", "BAD", "C"])
        self.assertEqual(out[1], {"id": "BAD", "error": "INVALID_INPUT"})
        self.assertEqual(out[0]["automatic_discount"], 45_000)
        self.assertEqual(out[2]["total"], 1_000)

    def test_order_and_length_preserved(self):
        records = [v1_record(i * 100_000) for i in range(10)]
        for index, record in enumerate(records):
            record["id"] = "R%d" % index
        records[3]["subtotal"] = None
        out = pricing.solve_all(records, version=1)
        self.assertEqual(len(out), 10)
        self.assertEqual([r["id"] for r in out], ["R%d" % i for i in range(10)])

    def test_empty_array(self):
        self.assertEqual(pricing.solve_all([], version=1), [])

    def test_result_keys_exact(self):
        out = pricing.solve_record(v1_record(500_000), version=1)
        self.assertEqual(set(out), {"id", "automatic_discount", "voucher_discount",
                                    "shipping", "total"})


class SamplePinTest(unittest.TestCase):

    def test_sample_v1(self):
        with open(SAMPLE_V1, encoding="utf-8") as fh:
            records = json.load(fh)
        self.assertEqual(pricing.solve_all(records, version=1), SAMPLE_EXPECTED)

    def test_sample_v2(self):
        with open(SAMPLE_V2, encoding="utf-8") as fh:
            records = json.load(fh)
        self.assertEqual(pricing.solve_all(records, version=2), SAMPLE_EXPECTED)


def run_cli(script, argv=(), stdin_text=None):
    return subprocess.run(
        [helpers.PYTHON, script, *argv],
        input=stdin_text,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


class CliTest(unittest.TestCase):
    """Both CLIs must read a file path argument and stdin."""

    def _write_json(self, payload):
        handle, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        self.addCleanup(os.unlink, path)
        return path

    def test_v1_file_argument(self):
        result = run_cli(V1, [SAMPLE_V1])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), SAMPLE_EXPECTED)

    def test_v1_stdin(self):
        with open(SAMPLE_V1, encoding="utf-8") as fh:
            result = run_cli(V1, stdin_text=fh.read())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), SAMPLE_EXPECTED)

    def test_v2_file_argument(self):
        result = run_cli(V2, [SAMPLE_V2])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), SAMPLE_EXPECTED)

    def test_v2_stdin(self):
        with open(SAMPLE_V2, encoding="utf-8") as fh:
            result = run_cli(V2, stdin_text=fh.read())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), SAMPLE_EXPECTED)

    def test_file_and_stdin_agree(self):
        from_file = run_cli(V1, [SAMPLE_V1])
        with open(SAMPLE_V1, encoding="utf-8") as fh:
            from_stdin = run_cli(V1, stdin_text=fh.read())
        self.assertEqual(from_file.returncode, 0, from_file.stderr)
        self.assertEqual(from_stdin.returncode, 0, from_stdin.stderr)
        self.assertEqual(json.loads(from_file.stdout), json.loads(from_stdin.stdout))

    def test_cli_keeps_going_past_an_invalid_record(self):
        path = self._write_json([
            {"id": "A", "subtotal": 500000, "shipping": 0, "voucher": False},
            {"id": "B", "subtotal": True, "shipping": 0, "voucher": False},
            {"id": "C", "subtotal": 0, "shipping": 0, "voucher": False},
        ])
        result = run_cli(V1, [path])
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual([r["id"] for r in out], ["A", "B", "C"])
        self.assertEqual(out[1], {"id": "B", "error": "INVALID_INPUT"})

    def test_v2_cli_rejects_missing_eligible_per_record(self):
        path = self._write_json([
            {"id": "A", "subtotal": 1000, "shipping": 0, "voucher": False},
            {"id": "B", "subtotal": 1000, "shipping": 0, "voucher": False,
             "eligible": 1000},
        ])
        result = run_cli(V2, [path])
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out[0], {"id": "A", "error": "INVALID_INPUT"})
        self.assertEqual(out[1]["total"], 1000)

    def test_empty_array_round_trip(self):
        result = run_cli(V1, stdin_text="[]")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [])


if __name__ == "__main__":
    unittest.main()
