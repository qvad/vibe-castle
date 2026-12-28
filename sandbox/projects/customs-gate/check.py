"""List the cargo lines that still miss a permit."""
import csv
import sys


def missing(rows):
    return [r["cargo"] for r in rows if not r["permit"]]


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        print("\n".join(missing(csv.DictReader(f))) or "all clear")
