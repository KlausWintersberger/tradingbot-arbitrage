"""Compare REST depth to a prior, uninterrupted same-market WebSocket observation."""
import argparse
import csv
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from feeds import number
from nba import connect
from paper import MAX_AGE, fresh


FIELDS = ("venue", "market", "book_id", "rest_sent_ms", "rest_received_ms", "rest_valid",
          "stream_received_ms", "stream_source_time", "receipt_gap_ms", "comparison",
          "best_prices_agree", "full_depth_agrees")


def depth(book):
    return tuple(tuple((number(p), number(q)) for p, q in book[side]) for side in ("yes", "no"))


def compare(db):
    streams = iter(db.execute("""
        SELECT e.venue,i.market,e.received,e.body FROM stream_events e
        LEFT JOIN instruments i ON i.key=e.ref ORDER BY e.received,e.id"""))
    frame = next(streams, None)
    latest = {}
    reads = db.execute("""
        SELECT i.venue,i.market,b.id,b.sent,b.received,b.body FROM books b
        JOIN instruments i ON i.key=b.ref ORDER BY b.received,b.id""")
    for venue, market, book_id, sent, received, raw in reads:
        while frame and frame[2] <= received:
            v, key, seen, body = frame
            if key is None:
                latest = {k: row for k, row in latest.items() if k[0] != v}
            else:
                latest[v, key] = seen, json.loads(body)
            frame = next(streams, None)
        book = json.loads(raw)
        row = dict(venue=venue, market=market, book_id=book_id, rest_sent_ms=sent,
                   rest_received_ms=received, rest_valid=book["valid"])
        prior = latest.get((venue, market))
        if prior is None:
            row["comparison"] = "no stream coverage"
        else:
            seen, pushed = prior
            row.update(stream_received_ms=seen, stream_source_time=pushed.get("exchange"), receipt_gap_ms=received-seen)
            if seen >= sent:
                row["comparison"] = "frame during request or same millisecond"
            elif received-seen > MAX_AGE or not pushed.get("exchange") or not fresh(pushed, received):
                row["comparison"] = "stale or unverified stream"
            else:
                rest_sides, stream_sides = depth(book), depth(pushed)
                row["comparison"] = "comparable"
                # On a binary book the two ask prices determine both best bids as well.
                best = lambda sides: tuple(side[0][0] if side else None for side in sides)
                row.update(best_prices_agree=best(rest_sides)==best(stream_sides),
                           full_depth_agrees=rest_sides==stream_sides)
        yield row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    parser.add_argument("--out",default="exports")
    args=parser.parse_args()
    dest=Path(args.out)
    dest.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with closing(connect(args.db)) as db, (dest/"transport_comparison.csv").open("w",newline="",encoding="utf-8") as out:
        db.execute("BEGIN")
        writer=csv.DictWriter(out,fieldnames=FIELDS)
        writer.writeheader()
        for row in compare(db):
            counts[row["comparison"]]+=1
            writer.writerow(row)
    print(json.dumps(counts,sort_keys=True))


if __name__=="__main__":
    main()
