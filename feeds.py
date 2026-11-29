"""Public, GET-only NBA snapshot adapters. All timestamps are Unix milliseconds UTC."""
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from decimal import Decimal as D
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

PM = "https://gateway.polymarket.us"
KA = "https://api.elections.kalshi.com/trade-api/v2"
TEAMS = set("ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split())
ALIASES = {"GS":"GSW","NO":"NOP","NY":"NYK","SA":"SAS","PHO":"PHX","UTAH":"UTA","WSH":"WAS","BRK":"BKN"}
PM_FEE = "0.0695"  # Standard API taker schedule, reviewed 2026-11-29.
PM_FEE_START = datetime(2026,11,21,5,1,tzinfo=timezone.utc).timestamp()*1000
PM_FEE_END = datetime(2027,1,1,5,tzinfo=timezone.utc).timestamp()*1000

def pm_api_fee(at):
    return PM_FEE if PM_FEE_START<=at<PM_FEE_END else None

def team(code):
    code = str(code).upper()
    code = ALIASES.get(code, code)
    if code not in TEAMS:
        raise ValueError("unknown NBA team " + code)
    return code

def clock():
    return time.time_ns() // 1_000_000

def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("missing timezone")
    return int(dt.timestamp() * 1000)

def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)

def digest(value):
    return hashlib.sha256(packed(value).encode()).hexdigest()

def number(value):
    x = D(str(value))
    if not x.is_finite():
        raise ValueError("nonfinite number")
    return x

class PublicFeed:
    def __init__(self, base):
        self.base = base
        self.next_at = 0

    def get(self, path, **params):
        url = self.base + path + ("?" + urlencode(params) if params else "")
        for attempt in range(4):
            time.sleep(max(0, self.next_at-time.monotonic()))
            self.next_at = time.monotonic() + (0.55 if self.base == PM else 0.3)
            start = clock()
            timer = time.perf_counter_ns()
            try:
                with urlopen(Request(url, headers={"User-Agent":"NBA-research/1.0","Cache-Control":"no-cache"}), timeout=12) as response:
                    body = response.read()
                    received = clock()
                    age = float(response.headers.get("Age", 0))
                    self.last_http = {k:response.headers.get(k) for k in ("Date","Age","Cache-Control","X-Cache","CF-Cache-Status","Last-Modified","ETag")}
                    self.last_http["rtt_ms"] = (time.perf_counter_ns()-timer)/1e6
                    self.last_http["retries"] = attempt
                timer=time.perf_counter_ns()
                payload=json.loads(body, parse_float=str)
                self.last_http["decode_ms"]=(time.perf_counter_ns()-timer)/1e6
                return payload, start, received, age
            except (OSError, URLError) as err:
                delay = 2**attempt
                if isinstance(err, HTTPError):
                    err.close()
                    if err.code != 429 and err.code < 500:
                        raise
                    retry = err.headers.get("Retry-After")
                    if retry:
                        try:
                            delay = max(delay, float(retry))
                        except ValueError:
                            delay = max(delay, (parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds())
                self.next_at = max(self.next_at, time.monotonic()+delay)
                if attempt == 3:
                    raise
                logging.warning("GET retry %s %s after %.1fs",path,err,delay)

def pm_discover(feed, now, horizon):
    result = []
    seen = set()
    for offset in range(0, 500, 10):
        page = feed.get("/v2/leagues/nba/events", limit=10, offset=offset, type="sport")[0]
        if page["league"]["slug"] != "nba":
            raise ValueError("unexpected league")
        events = page["events"]
        for e in events:
            if e["id"] in seen or e.get("live") or e.get("ended") or e.get("closed") or (e.get("eventState") or {}).get("live"):
                continue
            seen.add(e["id"])
            start = stamp(e["startTime"]) if e.get("startTime") else 0
            if not now < start <= horizon:
                continue
            for m in e.get("markets", []):
                if (m.get("sportsMarketType") != "basketball_team_full_game_winner"
                    or m.get("marketType") != "moneyline" or not m.get("active") or m.get("closed")
                    or m.get("status") != "MARKET_STATUS_OPEN" or stamp(m["gameStartTime"]) != start):
                    continue
                sides = m["marketSides"]
                if len(sides)!=2 or {s.get("long") for s in sides}!={True, False} or any(s["team"]["league"]!="nba" or not s.get("tradable") for s in sides):
                    continue
                try:
                    yes, no = [team(s["team"]["abbreviation"]) for s in sorted(sides,key=lambda s:not s["long"])]
                except ValueError as exc:
                    logging.warning("skipping %s: %s",m["slug"],exc)
                    continue
                terms = [m.get("description"), m.get("contractTermsUrl")]
                result.append(dict(venue="PM", market=m["slug"], event=str(e["id"]), game=str(e.get("gameId","")),
                    yes=yes,no=no,start=start,status=m["status"],terms=terms,rule_hash=digest(terms),
                    rate=pm_api_fee(now),volume=None,raw=m))
        if len(events)<10:
            break
        if all(e.get("startTime") and stamp(e["startTime"])>horizon for e in events):
            break
    return result

def kalshi_rate(series,event):
    if event is None:
        return None
    kind=event.get("fee_type_override") or series.get("fee_type")
    multiplier=event.get("fee_multiplier_override")
    if multiplier is None:
        multiplier=series.get("fee_multiplier")
    if kind in {"quadratic","quadratic_with_maker_fees"} and multiplier is not None and number(multiplier)>=0:
        return str(D(".07")*number(multiplier))
    return None

def kalshi_discover(feed, now, horizon):
    series = feed.get("/series/KXNBAGAME")[0]["series"]
    groups = {}
    events = {}
    cursor = ""
    cursors = set()
    while True:
        page = feed.get("/events",series_ticker="KXNBAGAME",status="open",with_nested_markets="true",limit=200,cursor=cursor)[0]
        for event in page["events"]:
            if event.get("series_ticker")!="KXNBAGAME":
                continue
            ticker=event["event_ticker"]
            events[ticker]={k:v for k,v in event.items() if k!="markets"}
            for m in event.get("markets",[]):
                if m.get("event_ticker")==ticker and m.get("status")=="active" and m.get("market_type")=="binary" and number(m.get("notional_value_dollars",0))==1:
                    groups.setdefault(ticker,[]).append(m)
        cursor = page.get("cursor")
        if not cursor:
            break
        if cursor in cursors:
            raise ValueError("repeated Kalshi cursor")
        cursors.add(cursor)
    result = []
    for event, markets in groups.items():
        if len(markets)!=2 or not re.fullmatch(r"KXNBAGAME-\d{2}[A-Z]{3}\d{2}[A-Z]+", event):
            continue
        try:
            legs = [team(m["ticker"].removeprefix(event+"-")) for m in markets]
        except ValueError as exc:
            logging.warning("skipping %s: %s",event,exc)
            continue
        if len(set(legs))!=2:
            continue
        milestones = feed.get("/milestones", related_event_ticker=event, limit=100)[0]["milestones"]
        games = [x for x in milestones if event in (x.get("related_event_tickers",[])+x.get("primary_event_tickers",[])) and x.get("type")=="basketball_game"]
        if len(games)!=1:
            logging.warning("no unique NBA milestone %s",event)
            continue
        game = games[0]
        start = stamp(game["start_date"])
        if not now < start <= horizon:
            continue
        for i,m in enumerate(markets):
            terms = [m.get("rules_primary"),m.get("rules_secondary"),series.get("contract_terms_url")]
            result.append(dict(venue="K",market=m["ticker"],event=event,game=game["id"],yes=legs[i],
                no=legs[1-i],start=start,status=m["status"],terms=terms,rule_hash=digest(terms),
                rate=kalshi_rate(series,events[event]),volume=m.get("volume_fp"),raw={"market":m,"milestone":game,"series":series,"event":events[event]}))
    return result

def levels(pairs):
    out = {}
    for price, qty in pairs:
        p, q = number(price), number(qty)
        if not 0<p<1 or q<=0 or p in out:
            raise ValueError("invalid or duplicate book level")
        out[p] = q
    return [[str(p),str(out[p])] for p in sorted(out)]

def complement(bids):
    return levels((1-number(p),q) for p,q in bids)

def snapshot(feed, m):
    key = quote(m["market"], safe="")
    if m["venue"]=="PM":
        raw, sent, received, age = feed.get("/v1/markets/"+key+"/book")
        timer=time.perf_counter_ns()
        b = raw["marketData"]
        if b["marketSlug"]!=m["market"]:
            raise ValueError("wrong Polymarket book")
        def side(rows):
            return levels((x["px"]["value"],x["qty"]) for x in rows)
        if any(x["px"].get("currency")!="USD" for x in b.get("bids",[])+b.get("offers",[])):
            raise ValueError("unexpected book currency")
        yes, no = side(b.get("offers",[])), complement((x["px"]["value"],x["qty"]) for x in b.get("bids",[]))
        exchange = b.get("transactTime")
        status = b.get("state")
        volume = b.get("stats",{}).get("sharesTraded")
    else:
        raw,sent,received,age = feed.get("/markets/"+key+"/orderbook",depth=0)
        timer=time.perf_counter_ns()
        b = raw["orderbook_fp"]
        yes, no = complement(b["no_dollars"] or []), complement(b["yes_dollars"] or [])
        exchange, status, volume = None,m["status"],m["volume"]
    valid = (status in {"active","MARKET_STATE_OPEN"} and received < m["start"] and
             (m["venue"]=="K" or (exchange is not None and -1000<=received-stamp(exchange)<=3000)) and
             0 <= received-sent <= 3000 and age<=2 and
             (not yes or not no or number(yes[0][0])+number(no[0][0])>=1))
    return dict(sent=sent,received=received,exchange=exchange,age=age,valid=valid,
                yes=yes,no=no,status=status,volume=volume,raw=raw,http=getattr(feed,"last_http",{}),
                processing_ms=(time.perf_counter_ns()-timer)/1e6)

def compare_quote(feed,m,book):
    key=quote(m["market"],safe="")
    if m["venue"]=="PM":
        raw,_,t,_=feed.get("/v1/markets/"+key+"/bbo")
        q=raw["marketData"]
        if q["marketSlug"]!=m["market"]:
            raise ValueError("quote identity mismatch")
        bid=(q.get("bestBid") or {}).get("value")
        ask=(q.get("bestAsk") or {}).get("value")
    else:
        raw,_,t,_=feed.get("/markets/"+key)
        q=raw["market"]
        if q["ticker"]!=m["market"]:
            raise ValueError("quote identity mismatch")
        bid,ask=q.get("yes_bid_dollars"),q.get("yes_ask_dollars")
    derived=[1-number(book["no"][0][0]) if book["no"] else None,number(book["yes"][0][0]) if book["yes"] else None]
    reported=[number(x) if x is not None else None for x in (bid,ask)]
    return dict(received=t,bid=bid,ask=ask,match=derived==reported and all(x is not None for x in derived),
                http=getattr(feed,"last_http",{}),exchange=q.get("transactTime"),raw=raw)
