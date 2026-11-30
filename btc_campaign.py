"""Bounded GET-only capture of the preregistered Kalshi Bitcoin expiry families."""
import argparse
from contextlib import contextmanager, closing
from decimal import Decimal
from email.utils import parsedate_to_datetime
import hashlib
import json
import logging
import math
from pathlib import Path
import shutil
import sqlite3
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zlib

from feeds import KA, clock, complement, kalshi_rate, number, packed, stamp

START = stamp("2026-11-30T00:15:00Z")
END = START + 7 * 24 * 3600_000
HOUR, SLOT, WINDOW = 3600_000, 5000, 480_000
FAMILIES = ("KXBTC", "KXBTCD")
RULE_URL = "https://assets.kalshi.com/contract_terms/BTC.pdf"
RULE_HASH = "7bba1b819bd027e69755c76ed082e1004eb9466e170c1ae38996cf7d52e322a6"
APP_ID = 0x42544334
MAX_RESPONSE = 4 * 1024 * 1024
TRANSFER_BUDGET = 3 * 1024**3
PROTOCOL = "btc-hourly-20261130-v1"

SCHEMA = """
CREATE TABLE config(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE payloads(hash TEXT PRIMARY KEY, z BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE requests(id INTEGER PRIMARY KEY, cycle INTEGER NOT NULL, kind TEXT NOT NULL,
  url TEXT NOT NULL, sent INTEGER NOT NULL, received INTEGER NOT NULL,
  http TEXT NOT NULL, hash TEXT REFERENCES payloads, error TEXT NOT NULL);
CREATE INDEX request_cycle ON requests(cycle);
CREATE TABLE selections(id INTEGER PRIMARY KEY, expiry INTEGER NOT NULL, mode TEXT NOT NULL,
  known_at INTEGER NOT NULL, body TEXT NOT NULL REFERENCES payloads,
  UNIQUE(expiry,mode,known_at));
CREATE INDEX selection_expiry ON selections(expiry,mode,id);
CREATE TABLE frames(cycle INTEGER PRIMARY KEY, expiry INTEGER NOT NULL, mode TEXT NOT NULL,
  selection INTEGER REFERENCES selections, batch INTEGER REFERENCES requests,
  complete INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL);
"""


def open_db(path, max_mib, dataset="prospective"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=5)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        app = con.execute("PRAGMA application_id").fetchone()[0]
        if not app:
            if con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError("Refusing to modify an unrelated database")
            con.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + f"PRAGMA application_id={APP_ID};")
            con.execute("INSERT INTO config VALUES('protocol',?)",(PROTOCOL,))
            con.execute("INSERT INTO config VALUES('dataset',?)",(dataset,))
            con.commit()
        elif app != APP_ID:
            raise ValueError("Unknown campaign database")
        if con.execute("SELECT value FROM config WHERE key='protocol'").fetchone() != (PROTOCOL,):
            raise ValueError("Different research protocol")
        if con.execute("SELECT value FROM config WHERE key='dataset'").fetchone() != (dataset,):
            raise ValueError("Synthetic and prospective records require separate databases")
        page_size = con.execute("PRAGMA page_size").fetchone()[0]
        max_pages = max_mib * 1024**2 // page_size
        if con.execute("PRAGMA page_count").fetchone()[0] >= max_pages:
            raise ValueError("Database already at requested capacity")
        con.execute(f"PRAGMA max_page_count={max_pages}")
        return con
    except BaseException:
        con.close()
        raise


def open_reader(path):
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    if con.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
        con.close()
        raise ValueError("Unknown campaign database")
    return con


@contextmanager
def writer_lock(path):
    """Kernel releases the writer lock on termination; an idle lock file is harmless."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with Path(str(path) + ".lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            import fcntl
        except ImportError:
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def store_bytes(con, body):
    key = hashlib.sha256(body).hexdigest()
    con.execute("INSERT OR IGNORE INTO payloads VALUES(?,?)", (key, zlib.compress(body, 3)))
    return key


def read_bytes(con, key):
    body = zlib.decompress(con.execute("SELECT z FROM payloads WHERE hash=?", (key,)).fetchone()[0])
    if hashlib.sha256(body).hexdigest() != key:
        raise ValueError("Evidence payload hash mismatch")
    return body


class Denied(RuntimeError):
    pass


class QuotaReached(RuntimeError):
    pass


class Transport:
    """Record one bounded attempt; subsequent sweeps recover after the recorded backoff."""
    def __init__(self, con):
        self.con = con
        self.last_at = 0.
        config = dict(con.execute("SELECT key, value FROM config"))
        self.next_ms = int(config.get("next_request_ms", 0))
        self.received_bytes = int(config.get("received_bytes", 0))
        self.failures = 0

    def get(self, cycle, kind, url, deadline):
        now = clock()
        if now < self.next_ms:
            raise OSError("Exchange or network backoff active")
        if self.received_bytes+MAX_RESPONSE+1 > TRANSFER_BUDGET:
            raise QuotaReached("Three-GiB transfer quota reached; restart leaves this database capped")
        delay = max(0., self.last_at + 0.55 - time.monotonic())
        if now + delay*1000 >= deadline:
            raise ValueError("Capture window ended")
        time.sleep(delay)
        sent = clock()
        if sent >= deadline:
            raise ValueError("Capture window ended")
        self.last_at = time.monotonic()
        header, body, error, code = {}, None, "", None
        next_ms = 0
        try:
            request = Request(url, headers={"User-Agent":"btc-public-research/1.0","Cache-Control":"no-cache"})
            with urlopen(request, timeout=min(10., max(.1,(deadline-sent)/1000))) as response:
                code = response.status
                body = response.read(MAX_RESPONSE+1)
                received = clock()
                self.received_bytes += len(body)
                header = {k:response.headers.get(k) for k in ("Date","Age","X-Cache","Cache-Control","ETag","Last-Modified","CF-Cache-Status")}
                if len(body)>MAX_RESPONSE:
                    body = None
                    raise ValueError("Response exceeded 4 MiB")
        except (HTTPError, OSError, ValueError) as exc:
            received, error = clock(), str(exc)[:300]
            self.failures = min(self.failures+1, 7)
            next_ms = received + min(5 * 2**(self.failures-1),300)*1000
            if isinstance(exc, HTTPError):
                code = exc.code
                retry = exc.headers.get("Retry-After", "")
                header["Retry-After"] = retry
                if retry:
                    try:
                        requested = received + int(float(retry)*1000)
                    except (ValueError, OverflowError):
                        try:
                            requested = int(parsedate_to_datetime(retry).timestamp()*1000)
                        except (TypeError, ValueError, OverflowError):
                            requested = next_ms
                    next_ms = max(next_ms, min(END, requested))
                exc.close()
        else:
            self.failures = 0
        header.update(status=code, rtt_ms=(time.monotonic()-self.last_at)*1000)
        with self.con:
            key = store_bytes(self.con, body) if body is not None else None
            request_id = self.con.execute("INSERT INTO requests(cycle,kind,url,sent,received,http,hash,error) VALUES(?,?,?,?,?,?,?,?)",
                       (cycle,kind,url,sent,received,packed(header),key,error)).lastrowid
            self.next_ms = next_ms
            self.con.execute("INSERT OR REPLACE INTO config VALUES('next_request_ms',?)", (str(next_ms),))
            self.con.execute("INSERT OR REPLACE INTO config VALUES('received_bytes',?)", (str(self.received_bytes),))
        if code in (401,403,451):
            raise Denied(f"Public access denied (HTTP {code})")
        if error:
            raise OSError(error)
        if received < sent or received >= deadline:
            raise ValueError("Clock moved backwards or reply missed capture deadline")
        if kind == "terms":
            return key, request_id
        return json.loads(body, parse_float=str), request_id


def active(m, event, expiry):
    return (m.get("event_ticker")==event and m.get("status")=="active" and m.get("market_type")=="binary"
            and m.get("close_time") and stamp(m["close_time"])==expiry and number(m.get("notional_value_dollars",0))==1)


def select_markets(series, events, expiry, fixed=None):
    """Pre-select a contiguous block of 8 complete $100 bins using only discovery-time volume."""
    selected_events = {}
    candidates = {}
    for family in FAMILIES:
        if series[family]["contract_terms_url"] != RULE_URL:
            raise ValueError("Changed contract template")
        eligible = [e for e in events[family] if e.get("series_ticker")==family and
                    (e.get("product_metadata") or {}).get("cadence")=="hourly" and
                    e.get("strike_date") and stamp(e["strike_date"])==expiry]
        if len(eligible)!=1:
            raise ValueError("Missing or ambiguous hourly "+family+" event")
        e = eligible[0]
        if (e.get("collateral_return_type")!=("MECNET" if family=="KXBTC" else "DIRECNET")
                or e.get("mutually_exclusive") is not (family=="KXBTC")):
            raise ValueError("Unexpected hourly event group")
        if kalshi_rate(series[family], e) is None:
            raise ValueError("Unsupported or missing trading fee")
        selected_events[e["event_ticker"]] = {k:v for k,v in e.items() if k!="markets"}
        for m in e["markets"]:
            if active(m,e["event_ticker"],expiry):
                if m["ticker"] in candidates:
                    raise ValueError("Duplicated listing")
                candidates[m["ticker"]] = m
    if fixed:
        chosen = set(fixed)
        if not chosen.issubset(candidates):
            raise ValueError("A frozen listing closed or disappeared")
    else:
        thresholds, bins = {}, {}
        for t,m in candidates.items():
            if t.startswith("KXBTCD-") and m.get("strike_type")=="greater":
                floor = number(m["floor_strike"])
                if floor in thresholds:
                    raise ValueError("Duplicate threshold strike")
                thresholds[floor] = t
            if t.startswith("KXBTC-") and m.get("strike_type")=="between":
                floor, cap = number(m["floor_strike"]), number(m["cap_strike"])
                if cap-floor==Decimal("99.99"):
                    if floor in bins:
                        raise ValueError("Duplicate price bin")
                    bins[floor] = (t, cap)
        chains = []
        for floor,(t,cap) in sorted(bins.items()):
            if floor-Decimal(".01") not in thresholds or cap not in thresholds:
                continue
            if not chains or floor-chains[-1][-1]!=100:
                chains.append([])
            chains[-1].append(floor)
        length = 8
        if not any(len(c)>=length for c in chains):
            raise ValueError("Fewer than eight contiguous $100 ranges with exact bounding thresholds")
        blocks = [c[i:i+length] for c in chains for i in range(len(c)-length+1)]
        # Maximize summed volume over range contracts. A tie selects the lowest first strike.
        block = max(blocks, key=lambda b:(sum(number(candidates[bins[x][0]].get("volume_fp") or 0) for x in b),-b[0]))
        chosen = {t for x in block for t in (bins[x][0],thresholds[x-Decimal(".01")],thresholds[bins[x][1]])}
    return dict(series=series,events=selected_events,markets={t:candidates[t] for t in sorted(chosen)})


def signature(cat):
    market_fields = ("rules_primary","rules_secondary","close_time","strike_type","market_type","floor_strike","cap_strike","event_ticker","notional_value_dollars")
    event_fields = ("settlement_sources","strike_date","collateral_return_type","mutually_exclusive","fee_type_override","fee_multiplier_override")
    return (sorted((t,[m.get(k) for k in market_fields]) for t,m in cat["markets"].items()),
            sorted((t,[e.get(k) for k in event_fields]) for t,e in cat["events"].items()),
            sorted((t,s["contract_terms_url"],s.get("fee_type"),s.get("fee_multiplier")) for t,s in cat["series"].items()))


def catalog(con, feed, cycle, expiry, mode, deadline):
    old = con.execute("SELECT id,known_at,body FROM selections WHERE expiry=? AND mode=? ORDER BY id DESC LIMIT 1",(expiry,mode)).fetchone()
    previous = json.loads(read_bytes(con,old[2])) if old else None
    if old and clock()<old[1]:
        raise ValueError("Wall clock precedes stored metadata")
    if old and 0 <= clock()-old[1] < 90_000:
        return old[0], previous
    rule_hash,_ = feed.get(cycle,"terms",RULE_URL,deadline)
    if rule_hash != RULE_HASH:
        raise ValueError("BTC rule PDF changed")
    series, events = {}, {}
    for family in FAMILIES:
        series[family] = feed.get(cycle,"series",KA+"/series/"+family,deadline)[0]["series"]
        if series[family]["ticker"]!=family:
            raise ValueError("Series identifier mismatch")
        params = dict(series_ticker=family,status="open",with_nested_markets="true",limit=200)
        events[family] = []
        for _ in range(3):
            data,_ = feed.get(cycle,"events",KA+"/events?"+urlencode(params),deadline)
            events[family].extend(data["events"])
            if not data.get("cursor"):
                break
            params["cursor"] = data["cursor"]
        else:
            raise ValueError("Discovery pagination limit reached")
    cat = select_markets(series, events, expiry, previous["markets"] if previous else None)
    cat["rule_sha256"] = rule_hash
    if previous and signature(cat)!=signature(previous):
        raise ValueError("Frozen contract rules, fee or settlement metadata changed")
    with con:
        key = store_bytes(con, packed(cat).encode())
        selection = con.execute("INSERT INTO selections(expiry,mode,known_at,body) VALUES(?,?,?,?)",(expiry,mode,clock(),key)).lastrowid
    return selection,cat


def decode_books(data, catalog, sent, received, http):
    if number(http.get("Age") or 0)!=0:
        raise ValueError("Cached or invalid HTTP Age on depth response")
    raw = data["orderbooks"]
    actual = [r["ticker"] for r in raw]
    if len(actual)!=len(catalog["markets"]) or set(actual)!=set(catalog["markets"]):
        raise ValueError("Partial, duplicate or unexpected batch ticker")
    out = {}
    for row in raw:
        t,book = row["ticker"],row["orderbook_fp"]
        if any(book[k] is not None and not isinstance(book[k],list) for k in ("yes_dollars","no_dollars")):
            raise ValueError("Unexpected order book shape")
        yes,no = complement(book["no_dollars"] or []),complement(book["yes_dollars"] or [])
        if yes and no and number(yes[0][0])+number(no[0][0])<1:
            raise ValueError("Crossed order book")
        out[t]=dict(ticker=t,event=catalog["markets"][t]["event_ticker"],venue="K",
                    status="active",sent=sent,received=received,http=http,exchange=None,yes=yes,no=no)
    return out


def capture(con,feed,cycle,expiry,mode,deadline):
    with con:
        inserted=con.execute("INSERT OR IGNORE INTO frames(cycle,expiry,mode,reason) VALUES(?,?,?,'interrupted_or_in_progress')",
                             (cycle,expiry,mode)).rowcount
    if not inserted:
        return
    try:
        selection,cat=catalog(con,feed,cycle,expiry,mode,deadline)
        query=urlencode([("tickers",t) for t in cat["markets"]])
        data,batch=feed.get(cycle,"batch",KA+"/markets/orderbooks?"+query,deadline)
        sent,received,http=con.execute("SELECT sent,received,http FROM requests WHERE id=?",(batch,)).fetchone()
        decode_books(data,cat,sent,received,json.loads(http))
        with con:
            con.execute("UPDATE frames SET selection=?,batch=?,complete=1,reason='' WHERE cycle=?", (selection,batch,cycle))
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,Denied,QuotaReached) as exc:
        with con:
            con.execute("UPDATE frames SET reason=? WHERE cycle=?", (str(exc)[:300],cycle))
        logging.warning("Incomplete BTC sample for %s (%s)", cycle,exc)
        if isinstance(exc,(Denied,QuotaReached)):
            raise


def frame_rows(con):
    # Release SQLite read locks before yielding to a potentially slow replay consumer.
    high=con.execute("SELECT max(cycle) FROM frames").fetchone()[0]
    last=-1
    sql="""SELECT f.cycle,f.expiry,f.mode,f.complete,f.reason,s.id,s.body,r.sent,r.received,r.http,r.hash
           FROM frames f LEFT JOIN selections s ON f.selection=s.id
           LEFT JOIN requests r ON f.batch=r.id WHERE f.cycle>? AND f.cycle<=? ORDER BY f.cycle LIMIT 128"""
    while high is not None and last<high:
        rows=con.execute(sql,(last,high)).fetchall()
        if not rows:
            return
        yield from rows
        last=rows[-1][0]


def iter_frames(path):
    """Yield immutable observations in UTC-slot order, explicitly retaining incomplete attempts."""
    with closing(open_reader(path)) as con:
        last_id,cat=None,{}
        for cycle,expiry,mode,complete,reason,selection,body,sent,received,http,key in frame_rows(con):
            if selection!=last_id:
                last_id=selection
                cat=json.loads(read_bytes(con,body)) if body else {}
            books={}
            if complete:
                books=decode_books(json.loads(read_bytes(con,key),parse_float=str),cat,sent,received,json.loads(http))
            yield dict(cycle=cycle,expiry=expiry,mode=mode,complete=bool(complete),reason=reason,
                       rule_sha256=cat.get("rule_sha256") if complete else None,
                       sent=sent,received=received,series=cat.get("series",{}),events=cat.get("events",{}),
                       markets=cat.get("markets",{}),books=books)


def status(path):
    with closing(open_reader(path)) as con:
        by_mode=[dict(mode=m,attempted=a,complete=n,expiries=e) for m,a,n,e in con.execute(
            "SELECT mode,count(*),sum(complete),count(DISTINCT CASE WHEN complete THEN expiry END) FROM frames GROUP BY mode")]
        last=con.execute("SELECT cycle,reason FROM frames ORDER BY cycle DESC LIMIT 1").fetchone()
        config=dict(con.execute("SELECT key,value FROM config"))
        cutoff=min(END,clock()//SLOT*SLOT)
        coverage=None
        if config["dataset"]=="prospective":
            windows=range((START//HOUR+1)*HOUR,END+1,HOUR)
            due=sum(max(0,min(cutoff,h)-max(START,h-WINDOW))//SLOT for h in windows)
            observed=con.execute("SELECT count(*) FROM frames WHERE mode='scheduled' AND complete AND cycle<?",(cutoff,)).fetchone()[0]
            coverage=dict(ended_windows=sum(h<=cutoff for h in windows),scheduled_slots_due=due,
                          completed_due_slots=observed,missed_or_incomplete_due_slots=due-observed)
        return dict(protocol=PROTOCOL,dataset=config["dataset"],response_body_bytes=int(config.get("received_bytes",0)),
                    start_utc_ms=START,end_utc_ms=END,by_mode=by_mode,
                    elapsed_scheduled_coverage=coverage,
                    last_cycle_ms=last[0] if last else None,last_issue=last[1] if last else None,
                    db_bytes=Path(path).stat().st_size,
                    request_failures=con.execute("SELECT count(*) FROM requests WHERE error<>''").fetchone()[0])


def collect(path,minutes,opportunistic,max_mib,confirmed_member_own_use=False,stop_file=None):
    if not confirmed_member_own_use:
        raise ValueError("Private API collection requires confirmed member own-use eligibility")
    deadline = END if minutes is None else min(END, clock()+int(minutes*60000))
    mode = "opportunistic" if opportunistic else "scheduled"
    with writer_lock(path), closing(open_db(path,max_mib)) as con:
        feed = Transport(con)
        last_log = 0
        archive_next = 0
        while (now:=clock()) < deadline:
            if stop_file and Path(stop_file).exists():
                logging.info("Stopping on configured marker")
                break
            slot = now//SLOT*SLOT
            expiry = (slot//HOUR+1)*HOUR
            next_time=max(START,slot+SLOT)
            if now>=START and (opportunistic or now>=expiry-WINDOW):
                if shutil.disk_usage(Path(path).parent).free<128*1024**2:
                    raise OSError("Less than 128 MiB free on database volume")
                if now>=archive_next:
                    capture(con,feed,slot,expiry,mode,min(deadline,expiry))
                    # Avoid discovery request storms when a family is absent or the rules changed.
                    failed=con.execute("SELECT complete FROM frames WHERE cycle=?", (slot,)).fetchone()
                    if failed and not failed[0]:
                        archive_next=max(clock()+25000,feed.next_ms)
                if now-last_log>=60_000:
                    logging.info("BTC campaign %s", packed(status(path)))
                    last_log=now
            elif now>=START:
                next_time=expiry-WINDOW
            time.sleep(max(0.,min(5.,(min(deadline,next_time)-clock())/1000)))
    return status(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    start=commands.add_parser("collect")
    start.add_argument("--db",type=Path,required=True)
    start.add_argument("--minutes",type=float,help="stop this invocation after this many wall-clock minutes")
    start.add_argument("--opportunistic",action="store_true",help="run a separate pilot cohort outside the scheduled window")
    start.add_argument("--max-mib",type=int,default=2048)
    start.add_argument("--confirmed-member-own-use",action="store_true",
                       help="operator confirms existing membership, accepted API terms and private use for own Kalshi trading")
    start.add_argument("--stop-file",type=Path,help="exit when this file exists")
    show=commands.add_parser("status")
    show.add_argument("--db",type=Path,required=True)
    show.add_argument("--require-data",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    if args.command=="status":
        info=status(args.db)
        print(packed(info),flush=True)
        return int(args.require_data and not any(row["complete"] for row in info["by_mode"]))
    if args.minutes is not None and (not math.isfinite(args.minutes) or not 0<args.minutes<=10080):
        parser.error("--minutes must be positive and within seven days")
    if not 4<=args.max_mib<=2048:
        parser.error("--max-mib must be between 4 and 2048")
    if not args.confirmed_member_own_use:
        parser.error("Private collector requires the operator's confirmed existing member own-use eligibility")
    try:
        print(packed(collect(args.db,args.minutes,args.opportunistic,args.max_mib,args.confirmed_member_own_use,args.stop_file)),flush=True)
    except KeyboardInterrupt:
        print(packed(status(args.db)),flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
