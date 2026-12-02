"""Shared test setup: put src/ on sys.path, hold the boundary tables."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PYTHON = sys.executable

# basis -> expected automatic_discount
AUTO_BOUNDARIES = [
    (0, 0),
    (419_999, 0),
    (420_000, 0),          # strictly greater than, so still no discount
    (420_001, 37_800),     # 420001*9//100, floored
    (777_777, 69_999),     # cap not yet reached
    (777_778, 70_000),     # cap binds from here on
    (1_000_000_000, 70_000),
]

# basis -> (expected automatic_discount, expected voucher_discount) with voucher=True
VOUCHER_BOUNDARIES = [
    (0, 0, 0),
    (664_999, 59_849, 0),        # below the voucher threshold
    (665_000, 59_850, 46_550),   # threshold reached; 16% cap trims the voucher
    (777_778, 70_000, 54_444),   # 777778*16//100 = 124444, minus 70000
    (862_499, 70_000, 67_999),   # last basis where the cap still trims
    (862_500, 70_000, 68_000),   # cap stops binding exactly here
    (1_000_000, 70_000, 68_000),
]
