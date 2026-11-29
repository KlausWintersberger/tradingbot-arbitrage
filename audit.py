"""Verify the stored public REST tape directly against original response levels."""
import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from decimal import Decimal
from pathlib import Path


def audit(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("SQLite integrity check failed")
    counts=Counter()
    fixtures=set()
    query="""SELECT venue,definition,body FROM books JOIN instruments ON ref=key ORDER BY books.id"""
    for venue,definition,body in db.execute(query):
        m,b=json.loads(definition),json.loads(body)
        if b["received"]<b["sent"]:
            raise ValueError("receipt precedes request")
        fixtures.add((m["start"],*sorted([m["yes"],m["no"]])))
        counts[venue+"_books"]+=1
        counts[venue+"_valid"]+=int(b["valid"])
        if venue=="PM":
            raw=b["raw"]["marketData"]
            if raw["marketSlug"]!=m["market"]:
                raise ValueError("book market mismatch")
            sides=([ (Decimal(x["px"]["value"]),Decimal(x["qty"])) for x in raw.get("offers",[]) ],
                   [ (1-Decimal(x["px"]["value"]),Decimal(x["qty"])) for x in raw.get("bids",[]) ])
        else:
            raw=b["raw"]["orderbook_fp"]
            sides=tuple([(1-Decimal(p),Decimal(q)) for p,q in raw[key] or []] for key in ("no_dollars","yes_dollars"))
        for side,original in zip(("yes","no"),sides):
            stored=[(Decimal(p),Decimal(q)) for p,q in b[side]]
            if sorted(original)!=stored:
                raise ValueError("depth mismatch for "+m["market"]+" "+side)
            counts["levels"]+=len(stored)
        if "quote_check" in b:
            counts["quote_checks"]+=1
            counts["quote_matches"]+=int(b["quote_check"]["match"])
    counts["fixtures"]=len(fixtures)
    if not fixtures:
        raise ValueError("no REST observations to verify")
    return dict(counts)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",default="nba.sqlite")
    args=cli.parse_args()
    with closing(sqlite3.connect(Path(args.db).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        print(json.dumps(audit(db),sort_keys=True))
