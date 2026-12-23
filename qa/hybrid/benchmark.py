"""Paired identical requests. Scores state, not just assistant text."""
import collections,json,queue,random,re,threading,time,urllib.request,os
from router import Router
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
scene=req("api/scene"); assert scene["id"]=="lake_house" and len(scene["devices"])==40
def snap():return {(d["device_id"],p["name"]):p["value"] for d in req("api/scene")["devices"] for p in d["parameters"]}
def edit(k,v):req("api/devices/"+k[0],{"param":k[1],"value":v})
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
    raise RuntimeError("edge timed out")
router=Router(scene["devices"],snap,edit,edge)
lights=[d for d in scene["devices"] if d["domain"]=="light"]
sensors=[d for d in scene["devices"] if d["domain"]=="sensor" and any(p["name"]=="temperature" for p in d["parameters"])]
rng=random.Random(8462)
cases=[]
def add(group,q,changes=(),number=None,pre=()):
    if any(c[1]==q for c in cases):return
    cases.append((group,q,dict(changes),number,dict(pre)))
# Simple commands using virtual device names, some intentional paraphrases outside grammar.
for d in lights:
    k=(d["device_id"],"on_off"); name=d["name"]
    for v,verbs in ((True,("Включи","Зажги","Будь добр, включи","Мне нужен свет: включи")),(False,("Выключи","Погаси","Будь добр, выключи","Пожалуйста, выключи"))):
        for verb in verbs:add("simple",f"{verb} {name}",[(k,v)],pre=[(k,not v)])
for d in sensors:
    k=(d["device_id"],"temperature"); name=d["name"];value=snap()[k]
    for q in (f"Какая температура на {name}",f"Скажи температуру {name}",f"Сколько градусов показывает {name}"):
        add("read",q,number=value)
for i in range(30):
    a,b=rng.sample(lights,2);ka=(a["device_id"],"on_off");kb=(b["device_id"],"on_off")
    add("compound",f"Включи {a['name']} и выключи {b['name']}",[(ka,True),(kb,False)],pre=[(ka,False),(kb,True)])
for d in lights:
    k=(d["device_id"],"on_off")
    add("exclude",f"Включи все светильники, кроме {d['name']}",[((a["device_id"],"on_off"),True) for a in lights if a!=d],pre=[((a["device_id"],"on_off"),False) for a in lights])
rng.shuffle(cases)
shard=int(os.getenv("SHARD","0"))
summary=collections.defaultdict(collections.Counter)
for i,(group,q,exp,num,pre) in enumerate(cases):
    if i%4!=shard:continue
    for mode in ("edge","hybrid"):
        req("api/reset",{})
        for k,v in pre.items():edit(k,v)
        before=snap(); t=time.monotonic()
        answer,route=router.ask(q) if mode=="hybrid" else (edge(q),"edge")
        seconds=time.monotonic()-t; after=snap()
        wrong=[str(k) for k,v in exp.items() if after.get(k)!=v]
        extra=[str(k) for k,v in before.items() if k not in exp and after.get(k)!=v]
        num_ok=num is None or float(num) in [float(x.replace(",",".")) for x in re.findall(r"(?<!\d)-?\d+(?:[,.]\d+)?",answer or "")]
        ok=bool(answer) and not wrong and not extra and num_ok
        row=dict(i=i,group=group,mode=mode,route=route,q=q,a=answer,ok=ok,wrong=wrong,extra=extra,seconds=round(seconds,4))
        print("HYBRID "+json.dumps(row,ensure_ascii=False),flush=True)
        s=summary[mode];s["n"]+=1;s["ok"]+=int(ok);s["local"]+=int(route=="hassil");s["extra"]+=int(bool(extra))
print("RESULT "+json.dumps(summary),flush=True)
