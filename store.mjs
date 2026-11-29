import { DatabaseSync } from 'node:sqlite';

export function database(path) {
  const db = new DatabaseSync(path);
  db.exec(`PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA busy_timeout=5000;
    CREATE TABLE IF NOT EXISTS observations(
      id INTEGER PRIMARY KEY, venue TEXT NOT NULL, slug TEXT NOT NULL,
      kind TEXT NOT NULL, received TEXT NOT NULL, exchange_time TEXT, raw TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS replay ON observations(venue,slug,received,id);
    CREATE VIEW IF NOT EXISTS levels AS
      SELECT o.id,o.venue,o.slug,o.received,o.exchange_time,s.value AS side,
        json_extract(l.value,'$.px.value') AS price,json_extract(l.value,'$.qty') AS quantity
      FROM observations o JOIN json_each('["bids","offers"]') s
      JOIN json_each(o.raw,'$.marketData.' || s.value) l WHERE kind IN ('book','ws_book');
    CREATE VIEW IF NOT EXISTS stats AS SELECT id,venue,slug,received,exchange_time,
      json_extract(raw,'$.marketData.stats.lastTradePx.value') AS last_price,
      json_extract(raw,'$.marketData.stats.sharesTraded') AS shares_traded,
      json_extract(raw,'$.marketData.stats.openInterest') AS open_interest
      FROM observations WHERE kind IN ('book','ws_book');
    CREATE VIEW IF NOT EXISTS terms AS SELECT id,venue,slug,received,
      json_extract(raw,'$.market.question') AS question,json_extract(raw,'$.market.description') AS description,
      json_extract(raw,'$.market.rules') AS rules,json_extract(raw,'$.market.resolutionSource') AS resolution_source
      FROM observations WHERE kind='metadata';`);
  return db;
}

export function record(db, slug, kind, raw, time=null, received=new Date().toISOString()) {
  db.prepare('INSERT INTO observations(venue,slug,kind,received,exchange_time,raw) VALUES(?,?,?,?,?,?)')
    .run('polymarket_us',slug,kind,received,time,raw);
}

function decimal(value) {
  if (!/^\d+(\.\d+)?$/.test(String(value))) throw Error('Invalid decimal');
  return String(value);
}

function compare(a,b) {
  const [ai,af=''] = a.split('.'), [bi,bf=''] = b.split('.');
  const digits = Math.max(af.length,bf.length);
  const left = BigInt(ai+af.padEnd(digits,'0')), right = BigInt(bi+bf.padEnd(digits,'0'));
  return left < right ? -1 : Number(left > right);
}

export function top(book,slug) {
  if (book?.marketSlug !== slug || (!Array.isArray(book.bids) && !Array.isArray(book.offers)))
    throw Error('Missing book or market mismatch');
  return ['bids','offers'].map(side => {
    let best=null;
    for (const level of book[side] ?? []) {
      const px=decimal(level.px.value), qty=decimal(level.qty);
      if (compare(px,'1')>0 || (level.px.currency && level.px.currency!=='USD')) throw Error('Invalid contract price');
      if (compare(qty,'0') && (best===null || compare(px,best)===(side==='bids'?1:-1))) best=px;
    }
    return best;
  });
}

export function matches(book,bbo,slug) {
  if (bbo?.marketSlug!==slug) throw Error('BBO market mismatch');
  const prices=top(book,slug);
  return prices.some(x=>x!==null) && prices.every((px,i)=>{
    const other=bbo[i?'bestAsk':'bestBid']?.value;
    return px===null ? other==null : other!=null && compare(px,decimal(other))===0;
  });
}
