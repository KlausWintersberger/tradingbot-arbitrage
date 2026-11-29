import { setTimeout as sleep } from 'node:timers/promises';
import { once } from 'node:events';
import { pathToFileURL } from 'node:url';
import { database, record, top, matches } from './store.mjs';
import { headers,streamSession } from './stream.mjs';

const gateway='https://gateway.polymarket.us';
const log=(event,detail)=>console.error(JSON.stringify({time:new Date().toISOString(),event,detail}));
const parse=text=>JSON.parse(text,(k,v,ctx)=>typeof v==='number'?ctx.source:v);
export async function get(path, request=fetch, pause=sleep) {
  for (let attempt=0; ; attempt++) {
    await pause(300);
    const response=await request(gateway+path,{redirect:'error',signal:AbortSignal.timeout(10000)});
    if (response.ok) {
      const raw=await response.text();
      return {raw,received:new Date().toISOString(),body:parse(raw)};
    }
    const e=Error('HTTP '+response.status+' '+path);
    const retry=response.headers.get('retry-after');
    const requested=retry && (/^\d+$/.test(retry)?Number(retry)*1000:Date.parse(retry)-Date.now());
    e.wait=Math.max(Number(requested)||0,0);
    await response.body?.cancel();
    if (attempt>=3 || (response.status!==429 && response.status<500)) throw e;
    const delay=Math.max(e.wait,1000*2**attempt);
    log('http_retry',{path,status:response.status,delay});
    await pause(delay);
  }
}

export async function capture(db,slug,kind,request=get) {
  if (!/^[\w-]+$/.test(slug)) throw Error('Invalid slug');
  const path=kind==='metadata'?'/v1/market/slug/'+slug:'/v1/markets/'+slug+'/'+kind;
  const {body,raw,received}=await request(path);
  const obj=kind==='metadata'?body.market:body.marketData;
  try {
    if ((obj?.marketSlug??obj?.slug)!==slug) throw Error('Market identity mismatch: '+kind);
    if (kind==='book') top(obj,slug);
  } catch(e) { record(db,slug,'rejected',raw,null,received); throw e; }
  record(db,slug,kind,raw,obj.transactTime??obj.updatedAt??null,received);
  return obj;
}

export async function verify(db,slug,request=get) {
  const first=await capture(db,slug,'book',request);
  const bbo=await capture(db,slug,'bbo',request);
  const last=await capture(db,slug,'book',request);
  const stable=matches(first,bbo,slug)&&matches(last,bbo,slug);
  const result={slug,stable,first:top(first,slug),bbo:[bbo.bestBid?.value,bbo.bestAsk?.value],last:top(last,slug)};
  record(db,slug,'verification',JSON.stringify(result));
  log('verification',result);
  return stable;
}

async function collect(db,slugs) {
  const refreshed=new Map(),backoff=new Map();
  for (;;) {
    for (const slug of slugs) {
      if (Date.now()<(backoff.get(slug)?.until??0)) continue;
      try {
        await capture(db,slug,'book');
        if (Date.now()-(refreshed.get(slug)??0)>300000) {
          await capture(db,slug,'metadata');
          refreshed.set(slug,Date.now());
        }
        backoff.delete(slug);
      } catch(e) {
        const delay=Math.min(60000,(backoff.get(slug)?.delay??1000)*2);
        backoff.set(slug,{delay,until:Date.now()+delay});
        const detail={slug,error:e.message,retryMs:Math.max(delay,e.wait||0)};
        record(db,slug,'poll_error',JSON.stringify(detail)); log('poll_error',detail);
        if (e.wait>0) await sleep(e.wait);
      }
    }
    await sleep(1000);
  }
}

async function stream(db,slugs) {
  const {POLYMARKET_KEY_ID:id,POLYMARKET_SECRET_KEY:secret}=process.env;
  if (!id || !secret) throw Error('Set both stream credential environment variables locally');
  headers(id,secret);
  let delay=1000;
  for (;;) {
    const start=Date.now();
    record(db,'','stream_start',JSON.stringify({slugs}));
    try { await streamSession(db,slugs,headers(id,secret)); }
    catch(e) {
      const detail={slugs,error:e.message};
      record(db,'','stream_gap',JSON.stringify(detail)); log('stream_gap',detail);
    }
    if (Date.now()-start>60000) delay=1000;
    await sleep(delay+Math.random()*500);
    delay=Math.min(60000,delay*2);
  }
}

export async function main([cmd,...args]) {
  if (cmd==='discover') {
    const {body}=await get('/v1/markets?active=true&closed=false&limit=100');
    for(const m of body.markets) console.log(m.slug);
    return;
  }
  const db=database(process.env.MARKET_DB??'markets.sqlite');
  if (cmd==='export') {
    const table=args[0]??'observations';
    if (!['observations','levels','terms','stats'].includes(table)) throw Error('Unknown export table');
    for (const row of db.prepare('SELECT * FROM '+table+' ORDER BY id').iterate())
      if (!process.stdout.write(JSON.stringify(row)+'\n')) await once(process.stdout,'drain');
    db.close(); return;
  }
  if (!['verify','collect','stream'].includes(cmd)) throw Error('Use discover, verify, collect, stream, or export');
  if (!args.length) {
    const {body}=await get('/v1/markets?active=true&closed=false&limit=10');
    args=body.markets.map(m=>m.slug).slice(0,5);
  }
  if (!args.length || args.length>100 || args.some(s=>!/^[\w-]+$/.test(s))) throw Error('Supply 1 to 100 valid market slugs');
  log('coverage',args);
  if(cmd==='verify') {
    let passed=false;
    let errors=0;
    for(const slug of args) {
      try { await capture(db,slug,'metadata'); passed=(await verify(db,slug))||passed; }
      catch(e) {
        errors++;
        const detail={slug,error:e.message};
        record(db,slug,'verify_error',JSON.stringify(detail));
        log('verify_error',detail);
      }
    }
    db.close();
    if (errors) throw Error('Unable to verify '+errors+' requested market(s)');
    if (!passed) throw Error('No independently matching nonempty book');
  } else if(cmd==='stream') await Promise.all([stream(db,args),collect(db,args)]);
  else await collect(db,args);
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
  main(process.argv.slice(2)).catch(e=>{log('fatal',e.cause?.code??e.message);process.exit(1);});
