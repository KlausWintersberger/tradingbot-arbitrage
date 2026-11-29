import { createPrivateKey,sign,randomUUID } from 'node:crypto';
import { record,top } from './store.mjs';
const path='/v1/ws/markets';

export function headers(keyId,secret,timestamp=Date.now().toString()) {
  const seed=Buffer.from(secret,'base64');
  if (![32,64].includes(seed.length) || !keyId) throw Error('Invalid stream credentials');
  const key=createPrivateKey({format:'der',type:'pkcs8',key:Buffer.concat([
    Buffer.from('302e020100300506032b657004220420','hex'),seed.subarray(0,32)])});
  return {'X-PM-Access-Key':keyId,'X-PM-Timestamp':timestamp,
    'X-PM-Signature':sign(null,Buffer.from(timestamp+'GET'+path),key).toString('base64')};
}

export function streamSession(db,slugs,auth) {
  return new Promise((resolve,reject)=>{
    const socket=new WebSocket('wss://api.polymarket.us'+path,{headers:auth});
    let timer, finished=false;
    function fail(reason) {
      if (finished) return;
      finished=true;
      clearTimeout(timer);
      socket.close();
      reject(Error(reason));
    }
    const arm=()=>{ clearTimeout(timer); timer=setTimeout(()=>fail('Market stream idle timeout'),45000); };
    arm();
    socket.onopen=()=>{
      for (const type of ['MARKET_DATA','TRADE']) socket.send(JSON.stringify({subscribe:{
        requestId:randomUUID(),subscriptionType:'SUBSCRIPTION_TYPE_'+type,marketSlugs:slugs}}));
    };
    socket.onmessage=({data})=>{
      if (finished) return;
      const received=new Date().toISOString();
      try {
        arm();
        const msg=JSON.parse(data);
        if (msg.error) throw Error('Exchange subscription error');
        const obj=msg.marketData ?? msg.trade;
        if (!obj) { record(db,'','ws_control',data,null,received); return; }
        if (!slugs.includes(obj.marketSlug)) throw Error('Unexpected market');
        if (msg.marketData) top(obj,obj.marketSlug);
        record(db,obj.marketSlug,msg.marketData?'ws_book':'trade',data,obj.transactTime??obj.tradeTime??null,received);
      } catch(e) { record(db,'','rejected',String(data),null,received); fail(e.message); }
    };
    socket.onerror=()=>fail('Market WebSocket connection error');
    socket.onclose=e=>fail('Market WebSocket closed '+e.code);
  });
}
