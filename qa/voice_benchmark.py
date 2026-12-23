"""100 synthetic Russian WAVs -> tiny-int8 Whisper -> GigaEdge virtual home."""
import json,os,queue,random,re,threading,time,urllib.request,wave,tempfile,collections
import numpy as np
from faster_whisper import WhisperModel
try:
    from piper_tts import PiperVoice
except ImportError:
    from piper import PiperVoice
BASE="http://127.0.0.1:8099/"
def req(path,data=None):
    r=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=15) as f:return json.load(f)
for _ in range(240):
    try:
        if req("api/scene")["assistant"]["ready"]:break
    except Exception:pass
    time.sleep(.5)
else:raise RuntimeError("model not ready")
scene=req("api/scene");assert scene["id"]=="lake_house" and len(scene["devices"])==40
def snap():return {(d["device_id"],p["name"]):p["value"] for d in req("api/scene")["devices"] for p in d["parameters"]}
def edit(k,v):req("api/devices/"+k[0],{"param":k[1],"value":v})
initial=snap()
lights=[d for d in scene["devices"] if d["domain"]=="light"]
sensors=[(d,p) for d in scene["devices"] for p in d["parameters"] if p["name"] in ("temperature","humidity")]
rng=random.Random(3017);cases=[];seen=set()
def add(group,q,changes=(),number=None,pre=()):
    if q in seen:return
    seen.add(q);cases.append((group,q,dict(changes),number,dict(pre)))
# 40 toggles, deliberately vary wording without feeding expected answer to recognizer.
pool=[]
for d in lights:
    for state,verb in ((True,"Включи"),(False,"Выключи")):
        for q in (f"{verb} {d['name']}",f"Пожалуйста, {verb.lower()} {d['name']}"):
            pool.append((q,d,state))
rng.shuffle(pool)
for q,d,state in pool[:40]:
    k=(d["device_id"],"on_off");add("toggle",q,[(k,state)],pre=[(k,not state)])
pool=[]
for d in lights:
    for spoken,v in (("двадцать",20),("сорок",40),("шестьдесят",60),("восемьдесят",80)):
        pool.append((f"Установи яркость {d['name']} на {spoken} процентов",d,v))
rng.shuffle(pool)
for q,d,v in pool[:30]:
    k=(d["device_id"],"light_brightness");on=(d["device_id"],"on_off")
    add("brightness",q,[(k,v),(on,True)],pre=[(k,10),(on,True)])
pool=[]
for d,p in sensors:
    n=d["name"];kind="влажность" if p["name"]=="humidity" else "температуру"
    for q in (f"Скажи {kind} по устройству {n}",f"Что показывает {n}?",f"Какие показания у {n}?",f"Подскажи, {kind}, {n}"):
        pool.append((q,p["value"]))
rng.shuffle(pool)
for q,v in pool:
    add("sensor",q,number=v)
    if len(cases)==100:break
assert len(cases)==100,len(cases)
rng.shuffle(cases)
shard=int(os.environ.get("SHARD","0"))
voices=[PiperVoice.load(f"/opt/voice/{n}.onnx") for n in ("irina","dmitri")]
stt=WhisperModel("/opt/voice/whisper-tiny",device="cpu",compute_type="int8",cpu_threads=2)
events=queue.Queue()
def listen():
    with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
        for line in r:
            if line.startswith(b"data: "):events.put(json.loads(line[6:]))
threading.Thread(target=listen,daemon=True).start();events.get(timeout=15)
def edge(q):
    while True:
        try:events.get_nowait()
        except queue.Empty:break
    req("api/chat",{"text":q})
    deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        try:e=events.get(timeout=max(.05,deadline-time.monotonic()))
        except queue.Empty:break
        if e.get("type")=="answer":return e["text"]
    return None
def normalize(s):return re.findall(r"[а-яёa-z0-9]+",(s or "").lower().replace("ё","е"))
def distance(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,d[j]+1,d[j-1]+(x!=y)))
        d=row
    return d[-1]
os.makedirs("/tmp/voiceqa",exist_ok=True)
for i,(group,q,expected,num,pre) in enumerate(cases):
    if i%4!=shard:continue
    tmp="/tmp/voiceqa/raw.wav"; wav=f"/tmp/voiceqa/command-{i:03}.wav"
    with wave.open(tmp,"wb") as w:voices[(i//2)%2].synthesize_wav(q,w)
    with wave.open(tmp,"rb") as w:
        assert w.getsampwidth()==2 and w.getnchannels()==1
        rate=w.getframerate();sig=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(np.float32)
    y=np.interp(np.arange(round(len(sig)*16000/rate))*rate/16000,np.arange(len(sig)),sig)
    noise=(i%5==0)
    if noise:
        rms=np.sqrt(np.mean(y*y)); y+=np.random.default_rng(i).normal(0,rms/10,y.shape) # ~20 dB SNR
    y=np.clip(y,-32768,32767).astype("<i2")
    with wave.open(wav,"wb") as w:w.setparams((1,2,16000,0,"NONE","not compressed"));w.writeframes(y.tobytes())
    assert len(y)<=15*16000
    t=time.monotonic();parts,_=stt.transcribe(y.astype(np.float32)/32768.0,language="ru",beam_size=5,condition_on_previous_text=False)
    text=" ".join(p.text.strip() for p in parts).strip();stt_time=time.monotonic()-t
    req("api/reset",{})
    for k,v in pre.items():edit(k,v)
    before=snap(); t=time.monotonic()
    answer=edge(text) if text else None; edge_time=time.monotonic()-t
    after=snap();wrong=[str(k) for k,v in expected.items() if after.get(k)!=v]
    extra=[str(k) for k,v in before.items() if k not in expected and after.get(k)!=v]
    num_ok=num is None or float(num) in [float(x.replace(",",".")) for x in re.findall(r"(?<!\d)-?\d+(?:[,.]\d+)?",answer or "")]
    nw=normalize(q);nt=normalize(text);ed=distance(nw,nt)
    print("VOICE "+json.dumps(dict(i=i,group=group,q=q,transcript=text,answer=answer,ok=bool(answer) and not wrong and not extra and num_ok,wrong=wrong,extra=extra,noise=noise,words=len(nw),word_errors=ed,exact=ed==0,stt_seconds=round(stt_time,3),edge_seconds=round(edge_time,3),audio_seconds=round(len(y)/16000,2),voice=("irina","dmitri")[(i//2)%2]),ensure_ascii=False),flush=True)
