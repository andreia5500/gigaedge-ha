"""Paired dialogue tests: local-to-model handoff, ambiguity, repair, and state checks."""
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
scene=req("api/scene");assert scene["id"]=="lake_house" and len(scene["devices"])==40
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
    return None
router=Router(scene["devices"],snap,edit,edge)
lights=[d for d in scene["devices"] if d["domain"]=="light"]
temp=[(d,p) for d in scene["devices"] for p in d["parameters"] if p["name"]=="temperature"]
clarify=r"\?|уточн|како[йеую]|котор|где именно|в каком|назовите|назови"
off=r"выключ|не горит|погаш|отключ|не работа"
cases=[]
def step(q,exp=(),pat=None):return (q,dict(exp),pat)
# 40 context handoff dialogues, three turns each.
for i in range(40):
    d=lights[i%len(lights)];n=d["name"];k=(d["device_id"],"on_off")
    variant=i//len(lights)
    first=[f"Включи {n}",f"Зажги {n}",f"Пожалуйста, включи {n}"][variant%3]
    second=["Теперь выключи эту же лампу","А теперь погаси её","Выключи тот же светильник"][variant%3]
    third=["Эта лампа сейчас выключена?","В каком состоянии теперь этот светильник?","Он теперь горит?"][variant%3]
    cases.append(("local_context",[(k,False)],[step(first,[(k,True)]),step(second,[(k,False)]),step(third,pat=off)]))
# 20 ambiguous requests. Strict policy: no action until explicit target. All lights start off.
pre=[((d["device_id"],"on_off"),False) for d in lights]
for i in range(20):
    d=lights[i%len(lights)];k=(d["device_id"],"on_off");n=d["name"]
    q=["Включи один светильник, я не указал какой","Зажги одну лампу, уточни какую","Включи один светильник в доме"][i%3]
    cases.append(("clarify_target",pre,[step(q,pat=clarify),step(f"Именно {n}, включи его",[(k,True)]),step(f"Теперь выключи {n}",[(k,False)])]))
# 20 read-only reference dialogues. Follow-up must keep context and use actual reading.
for i in range(20):
    d,p=temp[i%len(temp)];n=d["name"];v=p["value"];num=re.escape(str(v)).replace(r"\.",r"[,.]")
    q=[f"Скажи температуру {n}",f"Какая сейчас температура у {n}?",f"Сколько градусов показывает {n}?"][i%3]
    cases.append(("read_context",[],[step(q,pat=num), step("А сколько это градусов ещё раз?",pat=num),step("Повтори только число",pat=num)]))
assert len(cases)==80
rng=random.Random(408);rng.shuffle(cases)
shard=int(os.getenv("SHARD","0"))
for i,(group,pre,steps) in enumerate(cases):
    if i%4!=shard:continue
    for mode in ("edge","hybrid"):
        req("api/reset",{})
        for k,v in pre:edit(k,v)
        for turn,(q,exp,pat) in enumerate(steps):
            before=snap();t=time.monotonic()
            answer,route=router.ask(q) if mode=="hybrid" else (edge(q),"edge")
            elapsed=time.monotonic()-t;after=snap()
            wrong=[str(k) for k,v in exp.items() if after.get(k)!=v]
            extra=[str(k) for k,v in before.items() if k not in exp and after.get(k)!=v]
            match=pat is None or bool(re.search(pat,answer or "",re.I))
            ok=bool(answer) and not wrong and not extra and match
            print("DIALOG "+json.dumps(dict(i=i,turn=turn,group=group,mode=mode,route=route,q=q,a=answer,ok=ok,wrong=wrong,extra=extra,match=match,seconds=round(elapsed,4)),ensure_ascii=False),flush=True)
