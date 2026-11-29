"""Synthetic local WebSocket service. All signing keys are created in the test."""
import asyncio
import base64
import contextlib
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from feeds import clock, digest
from nba import connect, save
from streamfeed import URL, record_stream, signing, stream_tape
from test_nba import market, quotes


@unittest.skipUnless(importlib.util.find_spec("websockets") and importlib.util.find_spec("cryptography"),
                     "install requirements-stream.txt to test optional WebSockets")
@unittest.skipIf(os.environ.get("NBA_SKIP_LOOPBACK")=="1","local loopback disabled in this environment")
class SocketIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_signed_market_subscriptions_and_gap_recovery(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
        from websockets.asyncio.client import connect as ws_connect
        from websockets.asyncio.server import serve

        db = connect(":memory:")
        self.addCleanup(db.close)
        instant = clock()
        pm_key = ed25519.Ed25519PrivateKey.generate()
        k_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        signatures = []
        reconnect = asyncio.Event()
        sessions = []
        with tempfile.TemporaryDirectory() as tmp:
            pem = Path(tmp) / "temporary-test.pem"
            pem.write_bytes(k_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
            env = {"POLYMARKET_KEY_ID":"test","KALSHI_KEY_ID":"test","KALSHI_KEY_PATH":str(pem),
                   "POLYMARKET_SECRET_KEY":base64.b64encode(pm_key.private_bytes_raw()).decode()}
            for venue in ("PM","K"):
                m = dict(market(venue), start=instant+60000)
                save(db,instant,m,quotes(instant))
                db.execute("INSERT INTO watchlist VALUES(?,?,?,?)",(venue,m["market"],digest(m),m["start"]))
            db.commit()

            async def handler(ws):
                headers=ws.request.headers
                path=ws.request.path
                sub=json.loads(await ws.recv())
                ts=datetime.now(timezone.utc).isoformat()
                if path=="/v1/ws/markets":
                    payload=(headers["X-PM-Timestamp"]+"GET"+path).encode()
                    pm_key.public_key().verify(base64.b64decode(headers["X-PM-Signature"]),payload)
                    self.assertEqual(sub["subscribe"]["marketSlugs"],["PM1"])
                    self.assertEqual(sub["subscribe"]["subscriptionType"],"SUBSCRIPTION_TYPE_MARKET_DATA")
                    msg={"marketData":{"marketSlug":"PM1","bids":[],"offers":[{"px":{"currency":"USD","value":".53"},"qty":"4"}],
                                       "state":"MARKET_STATE_OPEN","transactTime":ts}}
                else:
                    payload=(headers["KALSHI-ACCESS-TIMESTAMP"]+"GET"+path).encode()
                    k_key.public_key().verify(base64.b64decode(headers["KALSHI-ACCESS-SIGNATURE"]),payload,
                        padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=32),hashes.SHA256())
                    self.assertEqual(sub["params"],{"channels":["orderbook_delta"],"market_tickers":["K1"]})
                    sessions.append(path)
                    msg={"type":"orderbook_snapshot","sid":1,"seq":1,"msg":{"market_ticker":"K1","ts":ts,
                         "yes_dollars_fp":[[".39","2"]],"no_dollars_fp":[[".57","1"]]}}
                signatures.append(path)
                await ws.send(json.dumps(msg))
                if path.endswith("ws/v2"):
                    if len(sessions)==1:
                        gap={"type":"orderbook_delta","sid":1,"seq":3,"msg":{"market_ticker":"K1"}}
                        await ws.send(json.dumps(gap))
                    else:
                        reconnect.set()
                await ws.wait_closed()

            async with serve(handler,"127.0.0.1",0) as server:
                host="ws://127.0.0.1:"+str(server.sockets[0].getsockname()[1])
                urls={"PM":host+"/v1/ws/markets","K":host+"/trade-api/ws/v2"}
                with patch.dict(os.environ,env),patch.dict(URL,urls):
                    tasks=[asyncio.create_task(record_stream(db,v,signing(v),ws_connect)) for v in urls]
                    try:
                        await asyncio.wait_for(reconnect.wait(),timeout=8)
                        for _ in range(100):
                            if db.execute("SELECT COUNT(*) FROM stream_events WHERE ref IS NOT NULL").fetchone()[0]>=3:
                                break
                            await asyncio.sleep(.01)
                    finally:
                        for task in tasks:
                            task.cancel()
                        for task in tasks:
                            with contextlib.suppress(asyncio.CancelledError):
                                await task
            self.assertIn("/v1/ws/markets",signatures)
            self.assertEqual(len(sessions),2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM stream_events WHERE ref IS NOT NULL").fetchone()[0],3)
            rows=list(stream_tape(db))
            self.assertTrue(any(len(records)==2 for _,records in rows))
            self.assertEqual(list(stream_tape(db,rows[0][0])),rows[1:])
