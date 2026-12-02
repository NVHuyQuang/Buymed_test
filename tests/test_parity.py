"""Regression: v2 with eligible == subtotal must behave exactly like v1."""
import json
import random
import unittest

import helpers

import pricing

SAMPLE_V1 = str(helpers.ROOT / "sample_v1.json")
SAMPLE_V2 = str(helpers.ROOT / "sample_v2.json")

PARITY_RECORDS = 2000
SEED = 20261202

# Every threshold, and the values either side of it.
INTERESTING = [
    0, 1,
    419_999, 420_000, 420_001,
    664_999, 665_000, 665_001,
    777_777, 777_778, 777_779,
    862_499, 862_500, 862_501,
    929_999, 930_000, 930_001,
    1_000_000,
    999_999_999, 1_000_000_000,
]


def build_records():
    """Deterministic spread over the thresholds plus random fill."""
    rng = random.Random(SEED)
    records = []
    for index in range(PARITY_RECORDS):
        if index < len(INTERESTING) * 2:
            subtotal = INTERESTING[index // 2]
        else:
            subtotal = rng.randint(0, 1_200_000)
        records.append({
            "id": "P%04d" % index,
            "subtotal": subtotal,
            "shipping": rng.choice([0, 1, 15_000, 30_000, 99_999]),
            "voucher": rng.choice([True, False]),
        })
    return records


class ParityTest(unittest.TestCase):

    def test_record_set_is_deterministic(self):
        self.assertEqual(build_records(), build_records())
        self.assertEqual(len(build_records()), PARITY_RECORDS)

    def test_record_set_covers_every_threshold(self):
        subtotals = {r["subtotal"] for r in build_records()}
        for value in INTERESTING:
            with self.subTest(value=value):
                self.assertIn(value, subtotals)

    def test_v2_matches_v1_when_eligible_equals_subtotal(self):
        records = build_records()
        v1_out = pricing.solve_all(records, version=1)
        v2_records = [dict(r, eligible=r["subtotal"]) for r in records]
        v2_out = pricing.solve_all(v2_records, version=2)
        self.assertEqual(v1_out, v2_out)

    def test_parity_holds_field_by_field(self):
        """Same assertion, but it names the first record that diverges."""
        records = build_records()
        for record in records:
            with self.subTest(id=record["id"], subtotal=record["subtotal"]):
                a = pricing.solve_record(record, version=1)
                b = pricing.solve_record(dict(record, eligible=record["subtotal"]),
                                         version=2)
                self.assertEqual(a, b)

    def test_voucher_true_parity(self):
        """Forces the voucher path on every record, not just the random half."""
        for record in build_records():
            forced = dict(record, voucher=True)
            with self.subTest(subtotal=forced["subtotal"]):
                a = pricing.solve_record(forced, version=1)
                b = pricing.solve_record(dict(forced, eligible=forced["subtotal"]),
                                         version=2)
                self.assertEqual(a, b)

    def test_sample_files_agree(self):
        """sample_v2.json is sample_v1.json with eligible == subtotal."""
        with open(SAMPLE_V1, encoding="utf-8") as fh:
            v1_records = json.load(fh)
        with open(SAMPLE_V2, encoding="utf-8") as fh:
            v2_records = json.load(fh)
        for record in v2_records:
            self.assertEqual(record["eligible"], record["subtotal"])
        self.assertEqual(pricing.solve_all(v1_records, version=1),
                         pricing.solve_all(v2_records, version=2))

    def test_v2_diverges_when_eligible_is_lower(self):
        """Guards against a v2 that silently ignores eligible and passes by luck."""
        record = {"id": "D", "subtotal": 1_000_000, "shipping": 0, "voucher": True}
        same = pricing.solve_record(dict(record, eligible=1_000_000), version=2)
        lower = pricing.solve_record(dict(record, eligible=400_000), version=2)
        self.assertNotEqual(same, lower)
        self.assertEqual(lower["automatic_discount"], 0)
        self.assertEqual(lower["voucher_discount"], 0)


if __name__ == "__main__":
    unittest.main()
