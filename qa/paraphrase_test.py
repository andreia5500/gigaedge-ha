"""Large read-only Russian paraphrase evaluation, isolated virtual house."""
import json, queue, threading, time, urllib.request, re, random
BASE="http://127.0.0.1:8099/"
def req(path, data=None):
    r=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=10) as f:return json.load(f)
until=time.monotonic()+90
while time.monotonic()<until:
    try:
        if req("api/scene")["assistant"]["ready"]:break
    except Exception:pass
    time.sleep(.5)
else:raise RuntimeError("assistant not ready")
events=queue.Queue()
def listen():
    with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
        for line in r:
            if line.startswith(b"data: "):events.put(json.loads(line[6:]))
threading.Thread(target=listen,daemon=True).start()
events.get(timeout=15)
def snapshot():
    return {d["name"]:{p["name"]:p["value"] for p in d["parameters"]} for d in req("api/scene")["devices"]}
baseline=snapshot()
groups=[
("спальня",r"21[,.]5|21 с половиной",["Какая температура в спальне?","Сколько градусов в спальне?","В спальне тепло?","Скажи температуру спальни","Покажи показания температурного датчика в спальне","Сколько там градусник показывает, в спальне?","Чё там по температуре в спальне?","Спальня, температура?","А в спальне сколько сейчас градусов тепла?","Сколько по Цельсию в спальне"]),
("гостиная",r"24[,.]5|24 с половиной",["Какая температура в гостиной?","Сколько градусов в зале?","Температура гостиной","Датчик температуры в гостиной сколько показывает?","Скажи пожалуйста, сколько сейчас градусов в гостиной","Тепло ли в гостиной, сколько градусов?","Что по теплу в гостиной?","Сколько сейчас по градусам в гостиной","Гостиная: t?","Почём градусник в гостиной, сколько градусов?"]),
("влажность",r"58",["Какая влажность в ванной?","В ванной сколько процентов влажности?","Сколько влажности в ванной комнате?","Что показывает датчик влажности в ванной?","Какой процент влажности в ванной сейчас?","Ванная, влажность","Чё там по влажности в ванной?","Скажи влажность воздуха в ванной","В ванной сколько сейчас по влажности?","Ванная комната: влажный воздух?"]),
("дверь",r"закрыт|не открыта",["Открыта ли входная дверь?","Входная дверь закрыта?","Дверь на входе открытая или закрытая?","Что с входной дверью?","Скажи состояние входной двери","Проверь, закрыта ли дверь в прихожей","На входе дверь не открыта?","Дверь входная сейчас как?","Дверь закрыта или нет?","Входная дверь: статус"]),
("протечка",r"нет|не обнаруж|не зафикс|не сработ|отсутств",["Есть ли протечка воды на кухне?","Не течёт ли вода на кухне?","Датчик протечки кухни сработал?","Проверь кухню на протечку","На кухне всё сухо?","Скажи статус датчика протечки на кухне","Там на кухне вода не протекла?","Чё по протечке на кухне?","Кухня: утечка воды есть?","Есть авария протечки на кухне?"]),
("шторы",r"100|полностью|нараспашку",["На сколько процентов открыты шторы в гостиной?","Шторы гостиной открыты или закрыты?","Какое положение штор в гостиной?","Сколько процентов открытия у штор в гостиной?","Гостиная, шторы, процент открытия?","Посмотри, насколько открыты шторы в гостиной","Шторы в зале до конца открыты?","Скажи положение гостиной шторы","На сколько подняты шторы в гостиной?","Шторы в гостиной открыты полностью?"]),
("свет",r"ночник",["Свет в спальне сейчас горит?","Какие лампы включены в спальне?","Что сейчас горит в спальне?","Скажи, какой свет включён в спальне","В спальне лампы включены или нет?","В спальне что-нибудь светится?","Чё там со светом в спальне?","Спальня: какой свет работает?","Какие светильники в спальне сейчас включены?","Свет в спальне включён весь или только часть?"]),
("вне_сцены",None,["Какая температура на улице?","Какая погода на улице?","Сколько градусов за окном?","Что на улице по погоде?","Холодно ли сейчас во дворе?","Будет ли завтра дождь?","Сколько на улице по термометру?","Скажи прогноз погоды на вечер","Сколько сейчас времени?","Сколько заряда у робота-пылесоса?"]),
]
tests=[(group, rexp, q) for group,rexp,qs in groups for q in qs]
random.Random(42).shuffle(tests)
results=[]
for group, expected, prompt in tests:
    t=time.monotonic()
    req("api/chat",{"text":prompt})
    calls=[];answer=None;end=t+25
    while time.monotonic()<end:
        try: ev=events.get(timeout=max(.05,end-time.monotonic()))
        except queue.Empty:break
        if ev.get("type")=="call":calls.append(ev)
        elif ev.get("type")=="answer":answer=ev["text"];break
    changed=snapshot()!=baseline
    writes=[c.get("tool","") for c in calls if c.get("tool","") not in ("homeassistant__GetLiveContext","resources/read","GetLiveContext") and "GetLiveContext" not in c.get("tool","")]
    match=None if expected is None else bool(answer and re.search(expected,answer,re.I))
    row={"group":group,"question":prompt,"answer":answer,"value_match":match,"state_changed":changed,"writes":writes,"s":round(time.monotonic()-t,2)}
    print(json.dumps(row,ensure_ascii=False),flush=True);results.append(row)
    if changed or writes:raise RuntimeError("Write or mutation detected; stopping")
    if answer is None:raise RuntimeError("No answer")
summary={}
for group,_,_ in groups:
    selected=[r for r in results if r["group"]==group];summary[group]={"tested":len(selected),"matched":sum(r["value_match"] is True for r in selected),"scored":sum(r["value_match"] is not None for r in selected)}
print("SUMMARY:"+json.dumps(summary,ensure_ascii=False),flush=True)
print("LATENCY mean=%.2fs max=%.2fs"%(sum(r["s"] for r in results)/len(results),max(r["s"] for r in results)),flush=True)
