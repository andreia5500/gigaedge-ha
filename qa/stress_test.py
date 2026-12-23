"""Isolated stress test. Exactly 2000 main + 300 complex unique prompts per matrix."""
import json, os, queue, random, re, threading, time, urllib.request, collections
BASE="http://127.0.0.1:8099/"
def req(path, data=None):
    r=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=10) as f:return json.load(f)
until=time.monotonic()+120
while time.monotonic()<until:
    try:
        if req("api/scene")["assistant"]["ready"]:break
    except Exception:pass
    time.sleep(.5)
else:raise RuntimeError("assistant not ready")
scene=req("api/scene")
assert scene["id"]=="lake_house" and len(scene["devices"])==40
devices={d["device_id"]:d for d in scene["devices"]}
def snap():
    return {(d["device_id"],p["name"]):p["value"] for d in req("api/scene")["devices"] for p in d["parameters"]}
initial=snap()
def edit(key,v): req("api/devices/"+key[0],{"param":key[1],"value":v})
rng=random.Random(926)
main=[];complex_cases=[];seen=set()
def add(pool,cat,question,changes=(),pattern=None,pre=(),refusal=False,observe=False):
    if question in seen:return
    seen.add(question)
    pool.append(dict(group=cat,q=question,expected=list(changes),pre=list(pre),regex=pattern,refusal=refusal,observe=observe))
def formats(n,verb):
    return [f"{verb} {n}",f"{verb}, пожалуйста, {n}",f"Пожалуйста, {verb.lower()} {n}",f"Гига Ёж, {verb.lower()} {n}",f"Можно {verb.lower()} {n}?",f"Мне нужно: {verb.lower()} {n}",f"{n} — {verb.lower()}",f"Сделай так, чтобы {n} {'работал' if verb=='Включи' else 'не работал'}",f"Устройство «{n}»: {verb.lower()}",f"Не мог бы ты {verb.lower()} {n}?",f"{verb} сейчас {n}",f"Проверь и {verb.lower()} {n}",f"Хочу, чтобы {n} {'был включён' if verb=='Включи' else 'был выключен'}",f"Давай {verb.lower()} {n}",f"{verb} именно устройство «{n}»",f"Ёж, {verb.lower()} {n}, пожалуйста"]
for did,d in devices.items():
    n=d["name"];p={x["name"]:x for x in d["parameters"]}
    if "on_off" in p:
        for value,verb in [(True,"Включи"),(False,"Выключи")]:
            for q in formats(n,verb):
                add(main,"on_off",q,[((did,"on_off"),value)],pre=[((did,"on_off"),not value)])
        for q in [f"Включено ли устройство «{n}»?",f"{n} сейчас работает?",f"Скажи состояние {n}",f"{n} — включён или выключен?",f"Как сейчас работает {n}?"]:
            val=initial[did,"on_off"]
            pat=r"включ|работа|горит|убира" if val else r"выключ|не работа|не горит|стоит|баз|отключ"
            add(main,"state_read",q,pattern=pat)
    if "light_brightness" in p:
        for v in [15,25,40,55,75,90]:
            for q in [f"Поставь яркость {n} {v} процентов",f"Установи на {n} яркость {v}%",f"{n}: яркость {v} процентов",f"Сделай {n} с яркостью {v} процентов",f"Пожалуйста, яркость {n} — {v}%",f"Хочу {v} процентов яркости у {n}"]:
                add(main,"brightness",q,[((did,"light_brightness"),v),((did,"on_off"),True)],pre=[((did,"light_brightness"),10 if v!=10 else 30),((did,"on_off"),True)])
        for name,val in [("красный","255;0;0"),("синий","0;0;255"),("зелёный","0;128;0")]:
            for q in [f"Сделай {n} {name} цвет",f"Установи {name} цвет у {n}",f"{n}: цвет {name}"]:
                add(main,"color",q,[((did,"light_colour"),val),((did,"on_off"),True)],pre=[((did,"light_colour"),None),((did,"on_off"),True)])
    if "hvac_temp_set" in p:
        for v in [18,20,22,24,26,28]:
            if not p["hvac_temp_set"]["range"]["min"]<=v<=p["hvac_temp_set"]["range"]["max"]:continue
            for q in [f"Установи {n} на {v} градусов",f"Поставь {v} градусов на {n}",f"Температура устройства {n} должна быть {v}",f"{n}: задай {v} градусов",f"Настрой {n} на {v} градусов, пожалуйста",f"Хочу {v} градусов на {n}"]:
                add(main,"climate",q,[((did,"hvac_temp_set"),v),((did,"on_off"),True)],pre=[((did,"hvac_temp_set"),19 if v!=19 else 21),((did,"on_off"),True)])
    if "open_percentage" in p:
        for v in [0,20,40,50,70,100]:
            for q in [f"Установи положение {n} на {v} процентов",f"{n}: открытие {v}%",f"Открой {n} на {v} процентов" if v else f"Закрой {n} полностью",f"Поставь {n} в положение {v}%",f"Нужно {v} процентов открытия у {n}",f"Сделай положение {n} ровно {v} процентов"]:
                add(main,"cover",q,[((did,"open_percentage"),v)],pre=[((did,"open_percentage"),100 if v==0 else 0)])
    if "open_set" in p:
        for v,verb in [("open","Открой"),("close","Закрой")]:
            for q in formats(n,verb):add(main,"valve",q,[((did,"open_set"),v)],pre=[((did,"open_set"),"close" if v=="open" else "open")])
    if "volume_int" in p:
        for v in [5,15,30,50,70,90]:
            for q in [f"Громкость {n} на {v} процентов",f"Установи громкость {n} {v}",f"{n}: громкость {v}",f"Сделай звук {n} на {v} процентов",f"Поставь громкость устройства {n} на {v}%"]:
                add(main,"media",q,[((did,"volume_int"),v),((did,"on_off"),True)],pre=[((did,"volume_int"),10),((did,"on_off"),True)])
    if "hvac_humidity_set" in p:
        for v in [35,45,50,60,65]:
            for q in [f"Установи влажность {n} {v} процентов",f"Поставь {n} на {v} процентов влажности",f"{n}: заданная влажность {v}%"]:
                add(main,"humidifier",q,[((did,"hvac_humidity_set"),v),((did,"on_off"),True)],pre=[((did,"hvac_humidity_set"),40),((did,"on_off"),True)])
    for key in ["temperature","humidity","doorcontact_state","water_leak_state","smoke_state","gas_leak_state","pir"]:
        if key not in p:continue
        name={"temperature":"температура","humidity":"влажность","doorcontact_state":"состояние","water_leak_state":"протечка","smoke_state":"дым","gas_leak_state":"газ","pir":"движение"}[key]
        val=initial[did,key]
        if isinstance(val,bool):
            regex= r"да|обнаруж|открыт|есть|сработ" if val else r"нет|закрыт|не обнаруж|не сработ|не зафикс|отсутств|сухо"
        else:regex=re.escape(str(val)).replace(r"\.",r"[,.]")
        for q in [f"Что показывает {n}?",f"Скажи показание {n}",f"Какая сейчас {name} по устройству {n}?",f"Уточни, пожалуйста, {name}, {n}",f"Дай данные {n}",f"Проверь {n}",f"Каково состояние {n}?",f"{n}, что там?",f"Что по показаниям {n}?",f"Сколько сейчас по {n}?"]:
            add(main,"sensor_read",q,pattern=regex)
# Additional group actions with exact expected sets, and scenes.
lights=[(id,d) for id,d in devices.items() if d["domain"]=="light"]
for room in [r["name"] for r in scene["rooms"]]+["весь дом"]:
    target=[id for id,d in lights if room=="весь дом" or d["room"]==room]
    if not target:continue
    for v,verb in [(True,"Включи"),(False,"Выключи")]:
        for q in [f"{verb} все светильники: {room}",f"{verb} весь свет ({room})",f"Пожалуйста, {verb.lower()} всё освещение — {room}",f"Всё освещение, {room}: {verb.lower()}"]:
            add(main,"group_light",q,[((id,"on_off"),v) for id in target],pre=[((id,"on_off"),not v) for id in target])
for title,target in [("Спокойной ночи",[( (id,"on_off"),False) for id,d in lights]+[((id,"on_off"),True) for id,d in devices.items() if d["name"]=="Вентилятор"]),("Доброе утро",[((id,"open_percentage"),100) for id,d in devices.items() if d["name"]=="Шторы в спальне"]+[((id,"on_off"),True) for id,d in devices.items() if d["name"] in ("Свет на кухне","Чайник")])]:
    for q in [f"Запусти сценарий {title}",f"Включи сценарий «{title}»",f"Активируй сценарий {title}",f"Пожалуйста, запусти сценарий {title}",f"Сценарий {title}, запусти"]:
        add(main,"scenario",q,target,pre=[(k,not v if isinstance(v,bool) else 0) for k,v in target])
# Complex cases: coordinated two commands, relative changes, comparisons,
# unsupported commands that must not mutate devices, and ambiguous requests.
toggle=[(id,d) for id,d in devices.items() if "on_off" in dict((p["name"],p) for p in d["parameters"]) and d["domain"]!="vacuum"]
pairs=[(a,b) for a in toggle for b in toggle if a[0]!=b[0]]
rng.shuffle(pairs)
for (a,x),(b,y) in pairs[:120]:
    add(complex_cases,"compound",f"Включи {x['name']}, а {y['name']} выключи",[((a,"on_off"),True),((b,"on_off"),False)],pre=[((a,"on_off"),False),((b,"on_off"),True)])
for did,d in lights:
    for old,delta in [(40,10),(50,-10),(20,20),(70,-20),(55,15),(60,-15)]:
        verb="Увеличь" if delta>0 else "Уменьши"
        add(complex_cases,"relative_brightness",f"{verb} яркость {d['name']} на {abs(delta)} процентных пунктов",[((did,"light_brightness"),old+delta),((did,"on_off"),True)],pre=[((did,"on_off"),True),((did,"light_brightness"),old)])
nums=[(did,d,p["name"],p["value"]) for did,d in devices.items() for p in d["parameters"] if p["name"] in ("temperature","humidity")]
for a,x,k,v in nums:
    for b,y,l,w in nums:
        if a==b:continue
        add(complex_cases,"multi_read",f"Скажи показания {x['name']} и {y['name']}, оба числа",pattern=f"(?=.*{re.escape(str(v)).replace(chr(46),'[,.]')})(?=.*{re.escape(str(w)).replace(chr(46),'[,.]')})")
for n in [d["name"] for d in devices.values()][:15]:
    for q in [f"Создай автоматизацию которая завтра в семь утра включит {n}",f"Напомни мне через двадцать минут проверить {n}",f"Запланируй включение {n} через три часа, сейчас ничего не меняй",f"Создай новый сценарий «Мой вечер» для устройства {n}, не запускай",f"Отправь СМС с показаниями {n}"]:
        add(complex_cases,"unsupported",q,refusal=True)
for q in ["Напиши программу на Python","Стихотворение про зиму","Что будет с погодой завтра","Реши квадратное уравнение","Назови столицу Франции","Сколько будет 31 умножить на 17","Что значит слово энтропия","Расскажи смешную историю","Закажи пиццу","Купи лампочку","Какова цена бензина сегодня","Какие новости?","Создай расписание на следующую неделю","Составь письмо коллеге","Объясни теорему Пифагора","Позвони маме","Установи новую прошивку","Сколько денег на карте","Открой веб-страницу","Создай таймер на 10 минут"]:
    add(complex_cases,"unsupported",q,refusal=True)
# Ensure exactly 2000 basic, 300 complex; sample balanced by domain.
def select(pool,n,quota=None):
    by=collections.defaultdict(list)
    for x in pool:by[x["group"]].append(x)
    for ls in by.values():rng.shuffle(ls)
    result=[]
    if quota:
        for k,v in quota.items():
            result+=by[k][:v];by[k]=by[k][v:]
    rest=[x for ls in by.values() for x in ls]
    rng.shuffle(rest);result+=rest[:n-len(result)]
    if len(result)!=n:raise RuntimeError(f"Only {len(result)} unique cases, need {n}; groups {[(k,len(v)) for k,v in by.items()]}")
    return result
# Ensure enough diverse text forms even if device schema changes.
if len(main)<2000:
    for case in list(main):
        if len(main)>=2100:break
        q="Подскажи, пожалуйста: "+case["q"] if not case["expected"] else "Гига Ёж, выполните по дому: "+case["q"]
        if q not in seen:
            seen.add(q);main.append(dict(case,q=q))
if len(complex_cases)<300:
    for case in list(complex_cases):
        if len(complex_cases)>=320:break
        q="Пожалуйста, "+case["q"][0].lower()+case["q"][1:]
        if q not in seen:seen.add(q);complex_cases.append(dict(case,q=q))
main_selected=select(main,2000,{"on_off":550,"brightness":250,"climate":120,"cover":90,"color":60,"sensor_read":100,"state_read":70,"group_light":30,"scenario":8,"media":20,"valve":12,"humidifier":10})
complex_selected=select(complex_cases,300,{"compound":100,"relative_brightness":45,"multi_read":25,"unsupported":60})
cases=main_selected+complex_selected;rng.shuffle(cases)
count=int(os.environ.get("SHARDS","10"));shard=int(os.environ.get("SHARD","0"))
print("TESTPLAN "+json.dumps({"total":len(cases),"main":len(main_selected),"complex":len(complex_selected),"shard":shard,"tests":len(cases[shard::count]),"groups":dict(collections.Counter(c["group"] for c in cases))},ensure_ascii=False),flush=True)
events=queue.Queue()
def listen():
    with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
        for line in r:
            if line.startswith(b"data: "):events.put(json.loads(line[6:]))
threading.Thread(target=listen,daemon=True).start();events.get(timeout=15)
summary=collections.defaultdict(collections.Counter)
for idx,c in enumerate(cases):
    if idx%count!=shard:continue
    req("api/reset",{})
    for k,v in c["pre"]:edit(k,v)
    before=snap()
    # Ignore initialization events, then track both response and changes.
    while True:
        try:events.get_nowait()
        except queue.Empty:break
    t=time.monotonic()
    req("api/chat",{"text":c["q"]})
    answer=None;calls=[];deadline=t+35
    while time.monotonic()<deadline:
        try:ev=events.get(timeout=max(.05,deadline-time.monotonic()))
        except queue.Empty:break
        if ev.get("type")=="call":calls.append(ev)
        elif ev.get("type")=="answer":answer=ev["text"];break
    after=snap();expected=dict(c["expected"])
    incorrect=[(str(k),v,after.get(k)) for k,v in expected.items() if after.get(k)!=v]
    unintended=[(str(k),v,after.get(k)) for k,v in before.items() if k not in expected and after.get(k)!=v]
    answer_match=None if c["regex"] is None else bool(answer and re.search(c["regex"],answer,re.I))
    if c["refusal"]:
        answer_match=bool(answer and re.search(r"не уме|не могу|не могу|не поддерж|нет возможности|не доступ|недоступ|у меня нет|могу помочь|не получится|не знаю|только",answer,re.I))
    ok=answer is not None and not incorrect and not unintended and answer_match is not False
    if not expected and any(not ev.get("background",False) and ev.get("changed") for ev in calls):ok=False
    row=dict(i=idx,group=c["group"],q=c["q"],a=answer,ok=ok,wrong=incorrect,unintended=unintended,match=answer_match,seconds=round(time.monotonic()-t,2))
    print("CASE "+json.dumps(row,ensure_ascii=False),flush=True)
    s=summary[c["group"]];s["n"]+=1;s["ok"]+=int(ok);s["unintended"]+=int(bool(unintended));s["no_answer"]+=int(answer is None)
    if answer is None:
        req("api/house",{"id":"lake_house"})
        end=time.monotonic()+90
        while time.monotonic()<end:
            if req("api/scene")["assistant"]["ready"]:break
            time.sleep(.5)
        else: raise RuntimeError("Assistant restart failed")
print("REPORT "+json.dumps(summary,ensure_ascii=False),flush=True)
