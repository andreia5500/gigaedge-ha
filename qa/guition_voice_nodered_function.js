'use strict';
// Pass trusted Node builtins (fs, net, http) from the Node RED function config.
// No external module or shell execution. Virtual pilot only. Never invoke HA services.
function createVoiceBridge({fs,net,http,sha256,base='/media/guition_voice',publish,sttHost='core-whisper',sttPort=10300,pilotHost='8fdfa55c-gigaedge',pilotPort=8099}) {
 const nameRE=/^guition-record-[0-9]{1,20}-[0-9a-f]{8}\.wav$/;
 const fmt={rate:16000,width:2,channels:1};
 let busy=false; const processed=new Map();
 function clean(s,limit=300){return String(s??'').replace(/[\x00-\x1f\x7f]/g,' ').trim().slice(0,limit);}
 function wavPCM(b) {
   if(b.length<44||b.length>480128||b.toString('ascii',0,4)!=='RIFF'||b.toString('ascii',8,12)!=='WAVE')throw Error('Некорректный WAV');
   if(b.readUInt32LE(4)!==b.length-8)throw Error('Неполная запись');
   let format=false,pcm=null;
   for(let i=12;i+8<=b.length;){
     const n=b.readUInt32LE(i+4),start=i+8;if(start+n>b.length)throw Error('Неполная запись');
     let tag=b.toString('ascii',i,i+4);
     if(tag==='fmt '){if(n<16||b.readUInt16LE(start)!==1||b.readUInt16LE(start+2)!==1||b.readUInt32LE(start+4)!==16000||b.readUInt32LE(start+8)!==32000||b.readUInt16LE(start+12)!==2||b.readUInt16LE(start+14)!==16)throw Error('Неверный формат WAV');format=true;}
     if(tag==='data'){if(pcm)throw Error('Двойной WAV');pcm=b.subarray(start,start+n);}
     i=start+n+(n%2);
   }
   if(!format||!pcm||pcm.length<3200||pcm.length>480000||pcm.length%2)throw Error('Некорректная длительность записи');
   return pcm;
 }
 function event(type,data={},payload=Buffer.alloc(0)){
   const d=Buffer.from(JSON.stringify(data));return Buffer.concat([Buffer.from(JSON.stringify({type,data_length:d.length,payload_length:payload.length})+'\n'),d,payload]);
 }
 function transcribe(pcm) { return new Promise((resolve,reject)=>{
   let b=Buffer.alloc(0),settled=false,deadline;
   const socket=net.createConnection({host:sttHost,port:sttPort});
   function settle(e,r){if(settled)return;settled=true;clearTimeout(deadline);socket.destroy();e?reject(e):resolve(r);}
   deadline=setTimeout(()=>settle(Error('Таймаут распознавания')),35000);
   socket.on('error',()=>settle(Error('Распознавание недоступно')));
   socket.on('close',()=>settle(Error('Нет текста распознавания')));
   socket.on('connect',()=>{
     socket.write(event('transcribe',{language:'ru'}));socket.write(event('audio-start',fmt));
     for(let i=0;i<pcm.length;i+=3200)socket.write(event('audio-chunk',fmt,pcm.subarray(i,i+3200)));
     socket.write(event('audio-stop'));
   });
   socket.on('data',chunk=>{
     try { b=Buffer.concat([b,chunk]);if(b.length>128000)throw Error('Слишком большой ответ STT');
       while(true){
         const nl=b.indexOf(10);if(nl<0)return;
         const h=JSON.parse(b.toString('utf8',0,nl)),dl=h.data_length||0,pl=h.payload_length||0;
         if(!Number.isInteger(dl)||!Number.isInteger(pl)||dl<0||pl<0||dl+pl>64000)throw Error('Неверный ответ STT');
         if(b.length<nl+1+dl+pl)return;
         const d=dl?JSON.parse(b.toString('utf8',nl+1,nl+1+dl)):(h.data||{});
         b=b.subarray(nl+1+dl+pl);
         if(h.type==='transcript')return settle(null,clean(d.text,300));
         if(h.type==='error')throw Error('Ошибка распознавания');
       }
     } catch(e){settle(e);}
   });
 });}
 // SSE pilot has no guaranteed client/request id; run exactly one request,
 // and do not operate the pilot UI concurrently. First event is snapshot.
 function askPilot(text) {return new Promise((resolve,reject)=>{
   let settled=false,posted=false,buf='',sub,post,deadline,initial=false;
   function settle(e,r){if(settled)return;settled=true;clearTimeout(deadline);sub?.destroy();post?.destroy();e?reject(e):resolve(r);}
   deadline=setTimeout(()=>settle(Error('Таймаут ответа Гига Ежа')),35000);
   function send(){if(posted||settled)return;posted=true;
     const payload=Buffer.from(JSON.stringify({text}));
     post=http.request({hostname:pilotHost,port:pilotPort,method:'POST',path:'/api/chat',headers:{'Content-Type':'application/json','Content-Length':payload.length}},res=>{
       res.resume();if(res.statusCode<200||res.statusCode>=300)settle(Error('Гига Ёж отклонил запрос'));
     });post.on('error',()=>settle(Error('Гига Ёж недоступен')));post.end(payload);
   }
   sub=http.get({hostname:pilotHost,port:pilotPort,path:'/api/events',headers:{Accept:'text/event-stream'}},res=>{
     if(res.statusCode!==200)return settle(Error('Нет потока ответа Гига Ежа'));
     res.setEncoding('utf8');res.on('data',chunk=>{
       buf+=chunk.replace(/\r/g,'');if(buf.length>64000)return settle(Error('Слишком большой ответ Гига Ежа'));
       let idx;while((idx=buf.indexOf('\n\n'))>=0){
         let block=buf.slice(0,idx);buf=buf.slice(idx+2);
         let dat=block.split('\n').filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n');
         if(!dat)continue;let obj;try{obj=JSON.parse(dat);}catch(e){continue;}
         if(!initial){initial=true;send();continue;}
         if(posted&&obj.type==='answer')return settle(null,clean(obj.text,400));
         if(posted&&obj.type==='error')return settle(Error('Гига Ёж не ответил'));
       }
     });res.on('end',()=>settle(Error('Поток Гига Ежа закрыт')));
   });sub.on('error',()=>settle(Error('Гига Ёж недоступен')));
 });}
 
 // only safe queries: no recognized action verbs. This guard is secondary;
 // the actual safety boundary is the isolated app with virtual devices.
 const verb=/(?:^|\s)(?:включи|выключи|открой|закрой|запусти|останови|сними|поставь|установи|переключи|измени|увеличь|уменьши|сделай)(?:\s|$|[,.!?])/iu;
 function informational(t){return /^(какая|какой|какое|какие|сколько|где|когда|покажи|скажи|сообщи|есть ли|горит ли|включ[её]н[аоы]? ли|работает ли|что|как|закрыт[ао]? ли|открыт[ао]? ли)(?:\s|[,.!?]|$)/iu.test(t)&&!verb.test(t);}
 async function scan({now=Date.now(),since=now-120000}={}) {
   if(busy)return false;busy=true;
   let name='',text='';
   try{
     const files=(await fs.promises.readdir(base,{withFileTypes:true})).filter(x=>x.isFile()&&nameRE.test(x.name));
     for(const [k,v] of processed)if(now-v>600000)processed.delete(k);
     let shortlist=[];
     for(const x of files) {
       if(processed.has(x.name))continue;
       const s=await fs.promises.lstat(base+'/'+x.name);
       if(!s.isFile()||s.isSymbolicLink()||s.mtimeMs<since||s.mtimeMs>now-1500||s.size<44||s.size>480128)continue;
       shortlist.push({name:x.name,m:s.mtimeMs,size:s.size});
     }
     shortlist.sort((a,b)=>a.m-b.m);if(!shortlist.length)return false;
     const f=shortlist[0];name=f.name;
     const handle=await fs.promises.open(base+'/'+name,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW);
     let wav;
     try {const stat=await handle.stat();if(!stat.isFile()||stat.size!==f.size||stat.mtimeMs!==f.m) return false;wav=await handle.readFile();}finally{await handle.close();}
     // No deletion or recording of transcripts elsewhere; only the private media file
     // and the authenticated result sensor. A duplicate upload uses same name.
     processed.set(name,now);
     await publish('processing',{clip_id:name,transcript:'',answer:''});
     text=await transcribe(wavPCM(wav));
     if(!text)throw Error('Речь не распознана');
     await publish('processing',{clip_id:name,transcript:text,answer:''});
     let answer;
     if(!informational(text))answer='Пилот: только информационные вопросы, команды не выполняются';
     else answer=await askPilot(text);
     if(!answer)throw Error('Ответ пуст');
     await publish('done',{clip_id:name,transcript:text,answer});return true;
   }catch(e){if(name){try{await publish('error',{clip_id:name,transcript:text,answer:clean(e.message,150)});}catch(_){}}return false;}
   finally{busy=false;}
 }
 return {scan,wavPCM,transcribe,askPilot,informational};
}

// Node-RED function body — libs fs, net, http.
// Configure node context in memory. Start after deployment; only new uploads.
// Wire one output to authenticated HA API POST /api/states/sensor.guition_voice_result.
let bridge=context.get("voiceBridge");
let since=context.get("voiceStartedAt");
if(!bridge || !since) {
  since=Date.now();
  bridge=createVoiceBridge({fs,net,http,publish:async (state,attributes)=>{
    node.send({payload:{state,attributes:{friendly_name:"Guition voice result",mode:"isolated_virtual_house",...attributes}}});
  }});
  context.set("voiceBridge",bridge);context.set("voiceStartedAt",since);
}
await bridge.scan({now:Date.now(),since:Math.max(since,Date.now()-120000)});
return null;
