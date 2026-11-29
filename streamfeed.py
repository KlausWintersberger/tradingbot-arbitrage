"""Optional authenticated, market-data-only WS transport with REST-controlled scope."""
import asyncio
import base64
import json
import logging
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from feeds import clock, complement, levels, number, packed, stamp, digest

URL = {"PM":"wss://api.polymarket.us/v1/ws/markets",
       "K":"wss://external-api-ws.kalshi.com/trade-api/ws/v2"}

def signing(venue):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519, padding
    if venue=="PM":
        key_id=os.environ["POLYMARKET_KEY_ID"]
        seed=base64.b64decode(os.environ["POLYMARKET_SECRET_KEY"],validate=True)
        if len(seed) not in (32,64):
            raise ValueError("invalid Polymarket US seed length")
        key=ed25519.Ed25519PrivateKey.from_private_bytes(seed[:32])
        def headers():
            ts=str(clock())
            sig=key.sign((ts+"GET/v1/ws/markets").encode())
            return {"X-PM-Access-Key":key_id,"X-PM-Timestamp":ts,"X-PM-Signature":base64.b64encode(sig).decode()}
    else:
        key_id=os.environ["KALSHI_KEY_ID"]
        key=serialization.load_pem_private_key(Path(os.environ["KALSHI_KEY_PATH"]).read_bytes(),password=None)
        def headers():
            ts=str(clock())
            sig=key.sign((ts+"GET/trade-api/ws/v2").encode(),padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=32),hashes.SHA256())
            return {"KALSHI-ACCESS-KEY":key_id,"KALSHI-ACCESS-TIMESTAMP":ts,"KALSHI-ACCESS-SIGNATURE":base64.b64encode(sig).decode()}
    return headers

class KalshiBook:
    def __init__(self):
        self.books={}
        self.seq=self.sid=None

    def update(self,frame):
        typ=frame["type"]
        if typ=="error":
            raise ValueError("Kalshi rejected subscription")
        if typ not in {"orderbook_snapshot","orderbook_delta"}:
            return
        msg=frame["msg"]
        key=msg["market_ticker"]
        if self.seq is not None and (frame["seq"]!=self.seq+1 or frame["sid"]!=self.sid):
            raise ValueError("Kalshi sequence gap")
        self.seq,self.sid=frame["seq"],frame["sid"]
        if typ=="orderbook_snapshot":
            self.books[key]={s:{number(p):number(q) for p,q in levels(msg.get(s+"_dollars_fp") or [])}
                             for s in ("yes","no")}
        else:
            side=self.books[key][msg["side"]]
            price=number(msg["price_dollars"])
            new=side.get(price,0)+number(msg["delta_fp"])
            if not 0<price<1 or new<0:
                raise ValueError("corrupt Kalshi delta")
            if new:
                side[price]=new
            else:
                side.pop(price,None)
        b=self.books[key]
        ts=(datetime.fromtimestamp(msg["ts_ms"]/1000,timezone.utc).isoformat()
            if msg.get("ts_ms") is not None else msg.get("ts"))
        return key,complement(b["no"].items()),complement(b["yes"].items()),ts,"active",None

def pm_update(frame):
    if frame.get("error"):
        raise ValueError("Polymarket rejected subscription")
    if "marketData" not in frame:
        return
    b=frame["marketData"]
    def side(rows):
        if any(r["px"].get("currency")!="USD" for r in rows):
            raise ValueError("unexpected book currency")
        return levels((r["px"]["value"],r["qty"]) for r in rows)
    return (b["marketSlug"],side(b.get("offers",[])),complement(side(b.get("bids",[]))),
            b.get("transactTime"),b.get("state"),b.get("stats",{}).get("sharesTraded"))

def active(db,venue,now):
    # Only subscribe to the latest complete REST watchlist; discard stale metadata.
    query="""SELECT key,definition FROM watchlist w JOIN instruments ON key=ref
        WHERE w.venue=? AND expires>?"""
    result={}
    for ref,raw in db.execute(query,(venue,now)):
        m=json.loads(raw)
        if m["start"]>now:
            result[m["market"]]=(ref,m)
    return result

async def record_stream(db,venue,headers,connect):
    delay=1
    while True:
        markets=active(db,venue,clock())
        if not markets:
            await asyncio.sleep(2)
            continue
        session=uuid.uuid4().hex
        with db:
            db.execute("INSERT INTO stream_events(venue,received) VALUES(?,?)",(venue,clock()))
        decoder=KalshiBook().update if venue=="K" else pm_update
        tickers=sorted(markets)
        request=({"subscribe":{"requestId":session,"subscriptionType":"SUBSCRIPTION_TYPE_MARKET_DATA","marketSlugs":tickers}}
                 if venue=="PM" else {"id":1,"cmd":"subscribe","params":{"channels":["orderbook_delta"],"market_tickers":tickers}})
        if len(tickers)>100:
            raise ValueError("stream watchlist limit exceeded")
        try:
            async with connect(URL[venue],additional_headers=headers(),open_timeout=10,ping_interval=15,
                               ping_timeout=10,close_timeout=2,max_queue=16) as ws:
                await ws.send(packed(request))
                last_msg=clock()
                while True:
                    try:
                        data=await asyncio.wait_for(ws.recv(),timeout=2)
                    except TimeoutError:
                        data=None
                    received=clock()
                    current=active(db,venue,received)
                    if set(current)!=set(markets):
                        break
                    if data is None:
                        if received-last_msg>45000:
                            raise TimeoutError("idle market socket")
                        continue
                    last_msg=received
                    frame=json.loads(data,parse_float=str)
                    row=decoder(frame)
                    if not row:
                        continue
                    key,yes,no,ts,status,volume=row
                    ref,m=current[key]
                    valid=(received<m["start"] and status in {"active","MARKET_STATE_OPEN"} and ts is not None and -1000<=received-stamp(ts)<=3000
                           and (not yes or not no or number(yes[0][0])+number(no[0][0])>=1))
                    b=dict(sent=received,received=received,exchange=ts,age=None,valid=valid,yes=yes,no=no,stream=True,
                           status=status,volume=volume if volume is not None else m["volume"],raw=frame)
                    with db:
                        db.execute("INSERT OR IGNORE INTO stream_events(venue,ref,received,body,dedupe) VALUES(?,?,?,?,?)",
                                   (venue,ref,received,packed(b),digest([session,key,frame.get("seq"),ts,frame])))
                    delay=1
        except (OSError,ValueError,KeyError,ArithmeticError,TimeoutError) as exc:
            logging.warning("%s stream interruption: %s",venue,type(exc).__name__)
            with db:
                db.execute("INSERT INTO issues VALUES(?,?,?)",(clock(),venue+" stream",type(exc).__name__))
        except Exception as exc:
            # A WebSocket handshake/close error is retryable; disk failure is fatal.
            if isinstance(exc,sqlite3.Error):
                raise
            logging.warning("%s socket closed: %s",venue,type(exc).__name__)
            with db:
                db.execute("INSERT INTO issues VALUES(?,?,?)",(clock(),venue+" stream",type(exc).__name__))
        finally:
            with db:
                db.execute("INSERT INTO stream_events(venue,received) VALUES(?,?)",(venue,clock()))
        await asyncio.sleep(delay)
        delay=min(30,2*delay)

async def run(db):
    from websockets.asyncio.client import connect
    pm,k=signing("PM"),signing("K")
    await asyncio.gather(record_stream(db,"PM",pm,connect),record_stream(db,"K",k,connect))

def stream_tape(db,after=-1):
    latest={}
    sql="""SELECT id,e.venue,ref,e.received,definition,body FROM stream_events e
           LEFT JOIN instruments ON key=ref WHERE id>=? ORDER BY id"""
    floor=0
    if after>=0:
        row=db.execute("SELECT received FROM stream_events WHERE id=?",(after,)).fetchone()
        if row:
            floor=db.execute("SELECT MIN(id) FROM stream_events WHERE received>=?",(row[0]-3000,)).fetchone()[0] or 0
    for i,venue,ref,now,meta,body in db.execute(sql,(floor,)):
        if ref is None:
            latest={k:v for k,v in latest.items() if k[0]!=venue}
        else:
            m,b=json.loads(meta),json.loads(body)
            latest[venue,m["market"]]=(m,b)
        latest={k:v for k,v in latest.items() if 0<=now-v[1]["received"]<=3000 and now<v[0]["start"]}
        if i>after and ref and latest:
            yield i,[item for item in latest.values() if item[0]["start"]==m["start"] and
                     {item[0]["yes"],item[0]["no"]}=={m["yes"],m["no"]}]
