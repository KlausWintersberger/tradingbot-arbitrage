import test from 'node:test';
import assert from 'node:assert/strict';
import { verify as verifySignature,createPrivateKey,createPublicKey } from 'node:crypto';
import { database,top,matches } from './store.mjs';
import { capture,verify,get } from './collector.mjs';
import { headers } from './stream.mjs';
const level=(value,qty)=>({px:{value,currency:'USD'},qty});
const book={marketSlug:'x',bids:[level('0.21','4'),level('0.6','0.01')],offers:[level('0.8','2')]};
const bbo={marketSlug:'x',bestBid:{value:'0.600'},bestAsk:{value:'0.80'}};
const reply=obj=>({body:{marketData:obj},raw:JSON.stringify({marketData:obj}),received:'2026-01-01T00:00:00Z'});

test('HTTP 429 honors retry-after before retrying the same public request',async()=>{
  const delays=[],requests=[];
  const responses=[new Response(null,{status:429,headers:{'Retry-After':'2'}}),new Response('{"ok":true}')];
  const fetcher=async url=>{ requests.push(url); return responses.shift(); };
  const result=await get('/v1/markets',fetcher,async ms=>delays.push(ms));
  assert.deepEqual(delays,[300,2000,300]);
  assert.deepEqual(requests,Array(2).fill('https://gateway.polymarket.us/v1/markets'));
  assert.deepEqual(result.body,{ok:true});
});

test('top uses positive fractional size and exact decimal comparisons',()=>{
  assert.deepEqual(top({...book,bids:[...book.bids,level('0.99','0')]},'x'),['0.6','0.8']);
  assert.ok(matches(book,bbo,'x'));
  assert.ok(!matches(book,{...bbo,bestBid:{value:'0.60000000000000001'}},'x'));
});
test('empty markets cannot pass verification',()=>{
  assert.equal(matches({marketSlug:'x',bids:[],offers:[]},{marketSlug:'x'},'x'),false);
});
test('quarantine wrong market and invalid prices',async()=>{
  const db=database(':memory:');
  for(const obj of [{...book,marketSlug:'y'},{...book,bids:[level('1.01','1')]}])
    await assert.rejects(capture(db,'x','book',async()=>reply(obj)));
  assert.equal(db.prepare("select count(*) n from observations where kind='rejected'").get().n,2);
  assert.equal(db.prepare('select count(*) n from levels').get().n,0);
  db.close();
});
test('bracket comparison persists evidence and full depth',async()=>{
  const db=database(':memory:');
  const request=async path=>reply(path.endsWith('/book')?book:bbo);
  assert.ok(await verify(db,'x',request));
  assert.equal(db.prepare('select count(*) n from levels').get().n,6);
  assert.equal(db.prepare('select count(*) n from observations').get().n,4);
  db.close();
});
test('stream authentication signs the precise handshake path',()=>{
  const seed=Buffer.alloc(32,7);
  const h=headers('test',seed.toString('base64'),'123');
  const key=createPrivateKey({format:'der',type:'pkcs8',key:Buffer.concat([Buffer.from('302e020100300506032b657004220420','hex'),seed])});
  assert.ok(verifySignature(null,Buffer.from('123GET/v1/ws/markets'),createPublicKey(key),Buffer.from(h['X-PM-Signature'],'base64')));
});
