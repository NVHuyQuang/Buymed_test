"""v2 CLI: python src/v2.py [input.json]   (reads stdin when no path given)."""
import sys

import pricing


def main(argv, stdin, stdout):
    stdout.write(pricing.run_cli(argv, stdin, version=2))
    stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], sys.stdin, sys.stdout))
