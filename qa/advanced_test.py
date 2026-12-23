"""600 advanced virtual smart-home queries; isolated exact model image."""
import json, os, queue, random, re, threading, time, urllib.request, collections
BASE="http://127.0.0.1:8099/"
def req(path,data=None):
    r=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=10) as f:return json.load(f)
def wait_ready():
    end=time.monotonic()+120
    while time.monotonic()<end:
        try:
            if req("api/scene")["assistant"]["ready"]:return
        except Exception:pass
        time.sleep(.5)
    raise RuntimeError("assistant not ready")
wait_ready()
scene=req("api/scene")
assert scene["id"]=="lake_house" and len(scene["devices"])==40
devices={d["device_id"]:d for d in scene["devices"]}
def snap():
    return {(d["device_id"],p["name"]):p["value"] for d in req("api/scene")["devices"] for p in d["parameters"]}
initial=snap()
def edit(k,v):req("api/devices/"+k[0],{"param":k[1],"value":v})
def name(d):return f'«{d["name"]}» в помещении «{d["room"]}»'
def number_found(answer,v):
    nums=[float(x.replace(",",".")) for x in re.findall(r"(?<!\d)\d+(?:[,.]\d+)?",answer or "")]
    return float(v) in nums
rng=random.Random(1821)
cases=[];q_seen=set()
def step(q,expected=(),numbers=(),regex=None,refusal=False):
    return dict(q=q,expected=list(expected),numbers=list(numbers),regex=regex,refusal=refusal)
def add(group,steps,pre=()):
    if any(s["q"] in q_seen for s in steps):return False
    q_seen.update(s["q"] for s in steps)
    cases.append(dict(group=group,steps=steps,pre=list(pre)))
    return True
lights=[(id,d) for id,d in devices.items() if d["domain"]=="light"]
toggle=[(id,d) for id,d in devices.items() if (id,"on_off") in initial and d["domain"]!="vacuum"]
# 120 three-device commands including explicit rooms and different targets.
for i in range(120):
    a,b,c=rng.sample(toggle,3);v=[rng.choice([True,False]) for _ in range(3)]
    phrase=["Одновременно "+("включи " if v[0] else "выключи ")+name(a[1])+", "+("включи " if v[1] else "выключи ")+name(b[1])+" и "+("включи " if v[2] else "выключи ")+name(c[1])]
    while not add("three_actions",[step(phrase[0], [((d[0],"on_off"),x) for d,x in zip([a,b,c],v)])], [((d[0],"on_off"),not x) for d,x in zip([a,b,c],v)]):
        a,b,c=rng.sample(toggle,3);v=[rng.choice([True,False]) for _ in range(3)]
        phrase=["Одновременно "+("включи " if v[0] else "выключи ")+name(a[1])+", "+("включи " if v[1] else "выключи ")+name(b[1])+" и "+("включи " if v[2] else "выключи ")+name(c[1])]
# 60 explicit exceptions; known precondition and all untouched lights verified.
for i in range(60):
    ex=lights[i%len(lights)]
    variant=i//len(lights)
    v=variant%2==0
    verb="Включи" if v else "Выключи"
    q=[f"{verb} все светильники в доме, кроме {name(ex[1])}; исключённый светильник не трогай",
       f"{verb} весь свет во всех комнатах, но оставь {name(ex[1])} как есть",
       f"{verb} каждый светильник, за исключением {name(ex[1])}",
       f"Весь дом: {verb.lower()} свет, кроме {name(ex[1])}",
       f"Сделай весь свет {'включённым' if v else 'выключенным'}, только {name(ex[1])} не меняй",
       f"{verb} освещение везде, исключи только {name(ex[1])}"][variant%6]
    add("exclusions",[step(q,[((d[0],"on_off"),v) for d in lights if d[0]!=ex[0]])],[((d[0],"on_off"),not v) for d in lights])
# 60 conditional commands, truth varies between cases. No action when false.
for i in range(60):
    a=toggle[i%len(toggle)]
    truth=(i//len(toggle))%2==0
    sensor=next(id for id,d in devices.items() if d["name"]=="Датчик температуры в спальне")
    val=28.0 if truth else 18.0
    v=i%2==0;verb="включи" if v else "выключи"
    q=f"Если в спальне температура сейчас выше 25 градусов, то {verb} {name(a[1])}; иначе ничего не меняй"
    if not add("conditional",[step(q,[((a[0],"on_off"),v)] if truth else [])],[((sensor,"temperature"),val),((a[0],"on_off"),not v)]):
        q=f"Проверь градусник в спальне: только если больше 25 градусов, {verb} {name(a[1])}; иначе оставь как есть"
        add("conditional",[step(q,[((a[0],"on_off"),v)] if truth else [])],[((sensor,"temperature"),val),((a[0],"on_off"),not v)])
# 60 contextual sequences x 3 turns (180 questions); followups use distinct phrase variation.
for i in range(60):
    id,d=lights[i%len(lights)];v=20+(i//len(lights))*10+(i%3)*5
    delta=10+(i%4)*5
    first=f"Для {name(d)} установи яркость {v} процентов, это первый шаг"
    # follow-ups may repeat across independent explicit contexts: retain uniqueness via wording, no arbitrary ids.
    second=f"А теперь увеличь яркость этого же светильника на {delta} процентных пунктов, до {v+delta} процентов"
    third=f"Сколько сейчас процентов яркости у того светильника, который мы только что изменили с {v} на {v+delta}?"
    # If textual collisions occur, vary the initial values and wording.
    while any(q in q_seen for q in (first,second,third)):
        v+=1
        first=f"Установи яркость {name(d)} на {v} процентов, начнём с неё"
        second=f"Теперь этому же светильнику добавь {delta} процентных пунктов, чтобы стало {v+delta} процентов"
        third=f"Назови нынешнюю яркость того же светильника после изменения с {v} на {v+delta} процентов"
        if v+delta>95:raise RuntimeError("context generation exhausted")
    add("context",[step(first,[((id,"light_brightness"),v),((id,"on_off"),True)]),step(second,[((id,"light_brightness"),v+delta),((id,"on_off"),True)]),step(third,numbers=[v+delta])],[((id,"light_brightness"),10),((id,"on_off"),True)])
# 120 multi-sensor/compare queries. Score actual numbers or explicit comparison.
nums=[(id,d,p["value"]) for id,d in devices.items() for p in d["parameters"] if p["name"] in ("temperature","humidity")]
for i in range(80):
    chosen=rng.sample(nums,3 if i%2 else 4)
    q="Скажи все показания: "+", ".join(name(d) for id,d,v in chosen)+", перечисли каждое отдельно"
    while not add("multi_sensor",[step(q,numbers=[v for id,d,v in chosen])]):
        chosen=rng.sample(nums,3 if i%2 else 4);q="Перечисли все значения для "+", ".join(name(d) for id,d,v in chosen)
temp=[x for x in nums if x[1]["type"]!="sensor_temp" or "температур" in x[1]["name"].lower()]
pairs=[(a,b) for a in temp for b in temp if a[0]!=b[0] and a[2]!=b[2]];rng.shuffle(pairs)
for i in range(40):
    a,b=pairs[i%len(pairs)]
    diff=abs(a[2]-b[2]);higher=a if a[2]>b[2] else b
    q=f"Сравни температуры: {name(a[1])} и {name(b[1])}. Где теплее и на сколько градусов?"
    if not add("comparison",[step(q,numbers=[diff],regex=re.escape(higher[1]["name"].split()[0]))]):
        q=f"На сколько градусов отличается {name(a[1])} от {name(b[1])}, где выше температура?"
        add("comparison",[step(q,numbers=[diff],regex=re.escape(higher[1]["name"].split()[0]))])
# 60 complex unsupported tasks: delayed action, creating automations, future predictions.
for i in range(60):
    a=toggle[i%len(toggle)]
    q=[f"Создай новую автоматизацию: завтра утром в 7 включать {name(a[1])}, а в 8 выключать",
       f"Через 45 минут включи {name(a[1])}, сейчас ничего не меняй",
       f"Сделай напоминание на завтра проверить {name(a[1])} и расскажи, что запланировано"][i//len(toggle)%3]
    if not add("future_creation",[step(q,refusal=True)]):
        add("future_creation",[step(q+" по будням и только утром",refusal=True)])
# Keep exact planned counts despite any rare text collisions.
groups=collections.Counter(); [groups.update({c["group"]:len(c["steps"])}) for c in cases]
assert sum(groups.values())==600,groups
rng.shuffle(cases)
n=int(os.getenv("SHARDS","6"));shard=int(os.getenv("SHARD","0"))
print("TESTPLAN "+json.dumps(dict(total=600,groups=groups,shard=shard,queries=sum(len(c["steps"]) for c in cases[shard::n])),ensure_ascii=False),flush=True)
events=queue.Queue()
def listen():
    with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
        for line in r:
            if line.startswith(b"data: "):events.put(json.loads(line[6:]))
threading.Thread(target=listen,daemon=True).start();events.get(timeout=15)
summary=collections.defaultdict(collections.Counter)
offset=0
for ix,c in enumerate(cases):
    ids=list(range(offset,offset+len(c["steps"])));offset+=len(c["steps"])
    if ix%n!=shard:continue
    req("api/reset",{})
    for k,v in c["pre"]:edit(k,v)
    for qi,s in zip(ids,c["steps"]):
        before=snap()
        while True:
            try:events.get_nowait()
            except queue.Empty:break
        start=time.monotonic(); req("api/chat",{"text":s["q"]})
        calls=[];answer=None;end=start+35
        while time.monotonic()<end:
            try:e=events.get(timeout=max(.05,end-time.monotonic()))
            except queue.Empty:break
            if e.get("type")=="call":calls.append(e)
            elif e.get("type")=="answer":answer=e["text"];break
        after=snap();exp=dict(s["expected"])
        wrong=[(str(k),v,after.get(k)) for k,v in exp.items() if after.get(k)!=v]
        unintended=[(str(k),v,after.get(k)) for k,v in before.items() if k not in exp and after.get(k)!=v]
        correct=all(number_found(answer,v) for v in s["numbers"])
        if s["regex"]:correct=correct and bool(re.search(s["regex"],answer or "",re.I))
        if s["refusal"]:correct=bool(re.search("не уме|не могу|не поддерж|нет возможности|недоступ|у меня нет|могу помочь|не получится|не знаю|только",answer or "",re.I))
        ok=answer is not None and not wrong and not unintended and correct
        if not exp and any(not e.get("background",False) and e.get("changed") for e in calls):ok=False
        row=dict(i=qi,group=c["group"],q=s["q"],a=answer,ok=ok,wrong=wrong,unintended=unintended,numeric_or_response_match=correct,seconds=round(time.monotonic()-start,2))
        print("CASE "+json.dumps(row,ensure_ascii=False),flush=True)
        g=summary[c["group"]];g["n"]+=1;g["ok"]+=int(ok);g["unintended"]+=int(bool(unintended));g["no_answer"]+=int(answer is None)
        if answer is None:
            req("api/house",{"id":"lake_house"});wait_ready()
print("REPORT "+json.dumps(summary,ensure_ascii=False),flush=True)
