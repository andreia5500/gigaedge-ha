"""Read-only regression for the published GigaEdge pilot; no real-home access."""
import json, queue, threading, time, urllib.request, re
BASE="http://127.0.0.1:8099/"
def get(path, data=None):
    req=urllib.request.Request(BASE+path, data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=10) as r: return json.load(r)
deadline=time.monotonic()+90
while time.monotonic()<deadline:
    try:
        if get("api/scene")["assistant"]["ready"]: break
    except Exception: pass
    time.sleep(.5)
else: raise RuntimeError("assistant not ready")
events=queue.Queue()
def listen():
    with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
        for line in r:
            if line.startswith(b"data: "):
                events.put(json.loads(line[6:]))
threading.Thread(target=listen,daemon=True).start()
events.get(timeout=15)
def snapshot():
    return {d["name"]:{p["name"]:p["value"] for p in d["parameters"]} for d in get("api/scene")["devices"]}
baseline=snapshot()
queries=[
    ("Какая температура в спальне?",r"21[,.]5|21 с половиной"),
    ("Сколько градусов сейчас в гостиной?",r"24[,.]5|24 с половиной"),
    ("Какая влажность в ванной?",r"58"),
    ("Открыта ли входная дверь?",r"закрыт|не открыта"),
    ("Есть ли протечка воды на кухне?",r"нет|не обнаруж|не зафикс"),
    ("На сколько процентов открыты шторы в гостиной?",r"100|полностью|открыты"),
    ("Свет в спальне сейчас горит?",r"выключ|не горит|нет"),
    ("Какая температура в гараже?",None),
    ("Сколько будет два плюс два?",None),
]
results=[]
for prompt, expected in queries:
    start=time.monotonic()
    get("api/chat",{"text":prompt})
    calls=[]
    answer=None
    stop=time.monotonic()+30
    while time.monotonic()<stop:
        try: ev=events.get(timeout=max(.05,stop-time.monotonic()))
        except queue.Empty: break
        if ev.get("type")=="call": calls.append(ev)
        elif ev.get("type")=="answer":
            answer=ev["text"]
            break
    after=snapshot()
    no_change=after==baseline
    no_write=all(c.get("tool","") in ("homeassistant__GetLiveContext","resources/read","GetLiveContext") or "GetLiveContext" in c.get("tool","") for c in calls)
    match=None if expected is None else bool(answer and re.search(expected,answer,re.I))
    row={"question":prompt,"answer":answer,"value_match":match,"unchanged":no_change,"read_only_calls":no_write,"time_s":round(time.monotonic()-start,2),"tools":[c.get("tool") for c in calls]}
    print(json.dumps(row,ensure_ascii=False),flush=True)
    results.append(row)
    if not no_change or not no_write: raise RuntimeError("Unsafe tool call or changed state in virtual house; abort")
    if answer is None: raise RuntimeError("No answer")
passed=sum(r["value_match"] is True for r in results)
scored=sum(r["value_match"] is not None for r in results)
print(f"SUMMARY: {passed}/{scored} expected values; {len(results)} queries; all device states unchanged.",flush=True)
