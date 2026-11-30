"""Independent whole-cent check of every base-case roll using only released CSVs."""
import csv
from decimal import Decimal
from pathlib import Path
import sys


def verify(directory):
    with (directory/"auction_rows.csv").open(encoding="utf-8",newline="") as f:
        auctions=sorted(csv.DictReader(f),key=lambda r:r["auction"])
    checked=0
    with (directory/"cash_benchmark.csv").open(encoding="utf-8",newline="") as f:
        for case in csv.DictReader(f):
            if case["case"]!="direct":
                continue
            cash=int(case["initial"])*100
            prior_maturity=None
            purchases=0
            for bill in auctions:
                if bill["auction"]<case["from_date"] or bill["maturity"]>case["through_date"]:
                    continue
                if prior_maturity and bill["auction"]<=prior_maturity:
                    continue
                units=cash//10_000
                if not units:
                    continue
                price_microdollars=Decimal(bill["price_per_100"])*1_000_000
                if price_microdollars!=int(price_microdollars):
                    raise ValueError("Auction needs finer price precision")
                debit_cents=(int(price_microdollars)*units+9_999)//10_000
                cash+=units*10_000-debit_cents
                purchases+=1
                prior_maturity=bill["maturity"]
            if cash!=Decimal(case["end_cash"])*100 or purchases!=int(case["purchases"]):
                raise ValueError("Balance or tender count disagrees for "+str(case))
            checked+=1
    if not checked:
        raise ValueError("No base cases present")
    return checked


if __name__=="__main__":
    print(f"Verified {verify(Path(sys.argv[1]))} base cases independently in integer cents.")
