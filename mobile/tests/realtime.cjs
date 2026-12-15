const ts = require('typescript');
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const tick = () => new Promise(resolve => setImmediate(resolve));
// Controllable clock: keepalive liveness windows are asserted without real sleeps.
let fakeNow = 1_700_000_000_000;
function harness(store) {
 const sockets=[], cleanups=[], states=[], timers=[], pings=[], appStateListeners=[];
 class Socket {
  static OPEN=1;
  readyState=1;
  sent=[];
  constructor(url,protocol,options){this.options=options;sockets.push(this);}
  send(value){this.sent.push(JSON.parse(value));}
  close(){this.onclose?.();}
 }
 const react={createContext:()=>({Provider:'Provider'}),useCallback:f=>f,useContext:()=>{},useEffect:f=>cleanups.push(f()),useMemo:f=>f(),useState:()=>[null,value=>states.push(value)],createElement:()=>{}};
 react.default=react;
 // React Native mock mirrors the real AppState contract so the provider's
 // foreground recovery can be driven from tests: addEventListener returns a
 // removable subscription exactly like the native module.
 const reactNative={AppState:{addEventListener:(event,cb)=>{const entry={event,cb,removed:false};appStateListeners.push(entry);return{remove:()=>{entry.removed=true}}}}};
 const code=ts.transpileModule(fs.readFileSync(require.resolve('../src/realtime.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
 const cursorCode=ts.transpileModule(fs.readFileSync(require.resolve('../src/realtimeCursor.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
 const cursorModule={exports:{}};
 vm.runInNewContext(cursorCode,{exports:cursorModule.exports});
 const exports={};
 vm.runInNewContext(code,{exports,WebSocket:Socket,Date:{now:()=>fakeNow},require:name=>name==='react'?react:name==='react-native'?reactNative:name==='expo-secure-store'?store:name==='./api'?{API_BASE:'https://dentalai.tr/api/mobile/v1'}:cursorModule.exports,setTimeout:f=>{timers.push(f);return timers.length},clearTimeout:()=>{},setInterval:(f,ms)=>{pings.push({f,ms,cleared:false});return pings.length},clearInterval:id=>{if(pings[id-1])pings[id-1].cleared=true}});
 return {render:(token,userId)=>exports.RealtimeProvider({token,userId,children:null}),sockets,cleanups,states,timers,pings,appStateListeners};
}
test('session replacement cancels delayed storage restore and stale socket reconnect',async()=>{
 const readers=[];
 const h=harness({getItemAsync:key=>new Promise(resolve=>readers.push({key,resolve})),setItemAsync:async()=>{}});
 h.render('old-token',1);h.cleanups[0]();h.render('new-token',2);
 readers[0].resolve('900');await tick();assert.equal(h.sockets.length,0);
 readers[1].resolve('1000');await tick();assert.equal(h.sockets.length,1);
 const ws=h.sockets[0];assert.equal(ws.options.headers.Authorization,'Bearer new-token');
 ws.onopen();assert.equal(ws.sent.find(x=>x.type==='resume').after_id,500);
 h.cleanups[1]();ws.onclose();ws.onmessage({data:JSON.stringify({type:'event',event_id:1001})});await tick();
 assert.equal(h.timers.length,0);
 assert.equal(h.states.filter(x=>x?.event_id===1001).length,0);
});
test('server event_id is applied once and cursor writes are serialized',async()=>{
 const writes=[], finish=[];
 const h=harness({getItemAsync:async()=> '900',setItemAsync:(key,value)=>new Promise(resolve=>{writes.push([key,value]);finish.push(resolve)})});
 h.render('token',7);await tick();const ws=h.sockets[0];ws.onopen();
 for(const id of [1001,1002,1002,950])ws.onmessage({data:JSON.stringify({type:'event',event_id:id,event_type:'MESSAGE_CREATED'})});
 await tick();assert.deepEqual(writes,[['dai.realtime.last_id.7','1001']]);
 finish[0]();await tick();assert.equal(writes[1][1],'1002');
 finish[1]();await tick();assert.equal(writes[2][1],'1002');
 finish[2]();await tick();
 assert.deepEqual(h.states.filter(x=>x?.event_id).map(x=>x.event_id),[1001,1002,950]);
 // Replay pagination uses its own page cursor, not a newer live event cursor.
 ws.onmessage({data:JSON.stringify({type:'resume_complete',has_more:true,last_event_id:975})});await tick();
 assert.equal(ws.sent.at(-1).after_id,975);h.cleanups[0]();
});
test('a reconnect storm keeps one socket per cycle and a stale timer cannot reconnect',async()=>{
 const h=harness({getItemAsync:async()=>'900',setItemAsync:async()=>{}});
 h.render('token',3);await tick();
 for(let cycle=0;cycle<3;cycle++){
  const before=h.sockets.length;const ws=h.sockets.at(-1);
  ws.onopen();ws.onerror(); // the error path closes the socket; onclose schedules exactly one reconnect
  assert.equal(h.sockets.length,before,'no socket is created before the backoff fires');
  h.timers.at(-1)();await tick();
  assert.equal(h.sockets.length,before+1,'each storm cycle creates exactly one replacement socket');
 }
 // Cleanup must neutralize the pending reconnect timer of the torn-down session.
 h.cleanups.at(-1)();
 const live=h.sockets.length;h.timers.at(-1)();await tick();
 assert.equal(h.sockets.length,live,'a timer belonging to a closed session must not reconnect');
 const stale=h.sockets.at(-1);stale.onclose();stale.onmessage({data:JSON.stringify({type:'event',event_id:1001})});
 await tick();
 assert.equal(h.states.filter(x=>x?.event_id===1001).length,0,'stale sockets cannot publish events');
});
test('connected sessions send a bounded app-level ping and a silent link is probed closed',async()=>{
 const h=harness({getItemAsync:async()=>'900',setItemAsync:async()=>{}});
 h.render('token',5);await tick();
 const ws=h.sockets[0];ws.onopen();
 // One 25 s keepalive interval owns liveness; nothing pings before onopen.
 assert.equal(h.pings.length,1);assert.equal(h.pings[0].ms,25000);
 h.pings[0].f();assert.deepEqual(ws.sent.filter(x=>x.type==='ping').length,1);
 // Fresh inbound traffic renews the liveness window; the next tick stays a ping.
 ws.onmessage({data:JSON.stringify({type:'pong'})});
 fakeNow+=25_000;h.pings[0].f();
 assert.equal(ws.sent.filter(x=>x.type==='ping').length,2);
 assert.equal(h.sockets.length,1,'a responsive link is never closed');
 // 71 s without any inbound frame: the probe closes the dead socket so the
 // bounded backoff reconnect replays durable events instead of waiting.
 fakeNow+=71_000;h.pings[0].f();
 assert.equal(h.sockets.length,1,'close does not create a socket; onclose schedules the reconnect');
 assert.equal(h.timers.length,1,'exactly one backoff reconnect is armed');
 h.cleanups[0]();
});
test('foreground return resumes missed durable events and revives a dead link immediately',async()=>{
 const h=harness({getItemAsync:async()=>'900',setItemAsync:async()=>{}});
 h.render('token',9);await tick();
 const ws=h.sockets[0];ws.onopen();
 const listener=h.appStateListeners[0];
 assert.equal(listener.removed,false);
 // OPEN socket on foreground: replay from the durable cursor instead of
 // waiting for the next natural event.
 ws.onmessage({data:JSON.stringify({type:'event',event_id:1001,event_type:'CLINIC_MESSAGE_CREATED'})});await tick();
 listener.cb('active');
 const resume=ws.sent.filter(x=>x.type==='resume').at(-1);
 assert.equal(resume.after_id,501,'resume replays after the accepted cursor (1001-500)');
 // Backgrounding tears the link down silently: onclose runs, then a foreground
 // activation must reconnect immediately without waiting for the backoff.
 ws.onclose();await tick();
 assert.equal(h.sockets.length,1);
 const before=h.sockets.length;listener.cb('active');await tick();
 assert.equal(h.sockets.length,before+1,'foreground on a dead link reconnects at once');
 assert.equal(h.timers.length,1,'no duplicate backoff timer races the manual reconnect');
 // The torn-down stale socket cannot leak events into the new session.
 const stale=h.sockets[0];
 h.cleanups[0]();assert.equal(listener.removed,true);
 stale.onmessage({data:JSON.stringify({type:'event',event_id:1002})});await tick();
 assert.equal(h.states.filter(x=>x?.event_id===1002).length,0);
});
test('teardown stops the keepalive interval and detaches the AppState listener',async()=>{
 const h=harness({getItemAsync:async()=>'900',setItemAsync:async()=>{}});
 h.render('token',11);await tick();
 const ws=h.sockets[0];ws.onopen();
 h.cleanups[0]();
 assert.equal(h.pings[0].cleared,true,'keepalive interval is cleared on teardown');
 assert.equal(h.appStateListeners[0].removed,true,'AppState subscription is removed on teardown');
 h.pings[0].f(); // a cleared interval tick must not resurrect anything
 assert.equal(h.timers.length,0);
});
