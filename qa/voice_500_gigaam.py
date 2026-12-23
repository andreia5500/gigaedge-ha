"""500 unique Russian synthetic clips, GigaAM v3 INT8 and isolated GigaEdge evaluation."""
import collections, json, os, queue, random, re, threading, time, urllib.request, wave, resource
from pathlib import Path
import numpy as np
import onnx_asr, onnxruntime as ort
from num2words import num2words
from piper import PiperVoice

BASE="http://127.0.0.1:8099/"
def req(path,data=None):
    r=urllib.request.Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=15) as f:return json.load(f)
def ready():
    for _ in range(240):
        try:
            if req("api/scene")["assistant"]["ready"]:return
        except Exception:pass
        time.sleep(.5)
    raise RuntimeError("model not ready")
ready()
scene=req("api/scene")
assert scene["id"]=="lake_house" and len(scene["devices"])==40
devices={d["device_id"]:d for d in scene["devices"]}
def snap():return {(d["device_id"],p["name"]):p["value"] for d in req("api/scene")["devices"] for p in d["parameters"]}
def edit(k,v):req("api/devices/"+k[0],{"param":k[1],"value":v})
initial=snap()
rng=random.Random(5002026)
groups=collections.defaultdict(list);seen=set()
def add(group,q,expected=(),pre=(),numbers=(),pattern=None,refusal=False):
    if q in seen:return
    seen.add(q);groups[group].append(dict(group=group,q=q,expected=list(expected),pre=list(pre),numbers=list(numbers),pattern=pattern,refusal=refusal))
def words(n):
    return num2words(n,lang="ru")
def speech(q):
    q=q.replace("%"," процентов ").replace("«","").replace("»","")
    return re.sub(r"(?<!\w)\d+(?:[,.]\d+)?",lambda m:words(int(m[0])) if m[0].isdigit() else words(float(m[0].replace(",","."))),q)
def label(d):return d["name"]
def key(d,p):return (d["device_id"],p)
lights=[d for d in devices.values() if d["domain"]=="light"]
covers=[d for d in devices.values() if key(d,"open_percentage") in initial]
toggles=[d for d in devices.values() if key(d,"on_off") in initial and d["domain"] not in ("vacuum","valve")]
assert lights and covers and toggles
for d in lights:
    n=label(d);k=key(d,"on_off")
    for v,verb in ((True,"Включи"),(False,"Выключи")):
        for q in (f"{verb} {n}",f"{verb}, пожалуйста, {n}",f"Пожалуйста, {verb.lower()} {n}",f"Ёж, {verb.lower()} {n}",f"Можно {verb.lower()} {n}?",f"Мне нужно {verb.lower()} {n}",f"{n}, {verb.lower()}",f"{verb} сейчас {n}",f"Не мог бы ты {verb.lower()} {n}?"):
            add("light_toggle",q,[(k,v)],[(k,not v)])
    b=key(d,"light_brightness")
    if b in initial:
        for v in (15,25,40,55,75,90):
            w=words(v)
            for q in (f"Поставь яркость {n} на {w} процентов",f"Установи на {n} яркость {w} процентов",f"{n}, яркость {w} процентов",f"Сделай {n} с яркостью {w} процентов",f"Пожалуйста, яркость {n} {w} процентов",f"Хочу {w} процентов яркости у {n}"):
                add("brightness",q,[(b,v),(k,True)],[(b,10),(k,True)])
for d in covers:
    n=label(d);k=key(d,"open_percentage")
    for v in (0,20,40,50,70,100):
        w=words(v)
        for q in (f"Установи положение {n} на {w} процентов",f"{n}, открытие {w} процентов",f"Открой {n} на {w} процентов" if v else f"Закрой {n} полностью",f"Поставь {n} в положение {w} процентов",f"Нужно {w} процентов открытия у {n}",f"Сделай положение {n} ровно {w} процентов",f"Пожалуйста, положение {n} {w} процентов"):
            add("curtains",q,[(k,v)],[(k,100 if v==0 else 0)])
# Use explicit yes/no lexical pattern; detect negation before affirmatives.
POS=r"(?<!не )включ[её]н|(?<!не )работа[ею]т|(?<!не )горит|(?<!не )актив[её]н"
NEG=r"выключ|отключ|не работа|не горит|не актив|останов"
for d in toggles:
    n=label(d);k=key(d,"on_off")
    for v in (True,False):
        for q in (f"Включено ли устройство {n}?",f"{n} сейчас работает?",f"Скажи состояние {n}",f"{n} включён или выключен?",f"Как сейчас работает {n}?"):
            # Distinct text, balanced preconditions.
            q=("Подскажи, пожалуйста, "+q[0].lower()+q[1:]) if v else q
            add("device_state",q,pre=[(k,v)],pattern=POS if v else NEG)
nums=[]
for d in devices.values():
    n=label(d)
    for p in d["parameters"]:
        k=p["name"];v=p["value"]
        if k not in ("temperature","humidity","doorcontact_state","water_leak_state","smoke_state","gas_leak_state","pir"):continue
        question={"temperature":"температура","humidity":"влажность","doorcontact_state":"состояние","water_leak_state":"протечка","smoke_state":"дым","gas_leak_state":"газ","pir":"движение"}[k]
        if isinstance(v,bool):
            neg=r"нет|закрыт|не обнаруж|не сработ|не зафикс|отсутств|сухо"
            pos=r"(?:^|[,. ]+)да(?:[,. !]|$)|(?<!не )обнаруж|(?<!не )открыт|(?<!не )сработ|(?<!не )зафикс"
            for q in (f"Что показывает {n}?",f"Скажи показание {n}",f"Какая сейчас {question} по устройству {n}?",f"Уточни, пожалуйста, {question}, {n}",f"Дай данные {n}",f"Каково состояние {n}?"):
                add("sensor",q,pattern=pos if v else neg)
        elif isinstance(v,(int,float)):
            nums.append((d,k,v))
            for q in (f"Что показывает {n}?",f"Скажи показание {n}",f"Какая сейчас {question} по устройству {n}?",f"Уточни, пожалуйста, {question}, {n}",f"Дай данные {n}",f"Каково состояние {n}?",f"Подскажи {question} по {n}",f"Сколько сейчас по {n}?"):
                add("sensor",q,numbers=[v])
for a in lights:
    for b in lights:
        if a==b:continue
        ka,kb=key(a,"on_off"),key(b,"on_off")
        add("compound",f"Включи {label(a)}, а {label(b)} выключи",[(ka,True),(kb,False)],[(ka,False),(kb,True)])
for a in lights:
    k=key(a,"light_brightness");on=key(a,"on_off")
    if k not in initial:continue
    for old,delta in ((40,10),(50,-10),(20,20),(70,-20),(55,15),(60,-15)):
        add("compound",f"{'Увеличь' if delta>0 else 'Уменьши'} яркость {label(a)} на {words(abs(delta))} процентных пунктов",[(k,old+delta),(on,True)],[(k,old),(on,True)])
for a,ka,va in nums:
    for b,kb,vb in nums:
        if a==b or va==vb:continue
        add("multi_sensor",f"Скажи показания {label(a)} и {label(b)}, оба числа",numbers=[va,vb])
sensor=next(d for d in devices.values() if d["name"]=="Датчик температуры в спальне")
for a in lights:
    for truth in (True,False):
        for state in (True,False):
            k=key(a,"on_off");v=28 if truth else 18;verb="включи" if state else "выключи"
            q=f"{'Если' if truth else 'Проверь, если'} в спальне температура сейчас выше двадцати пяти градусов, то {verb} {label(a)}, иначе ничего не меняй"
            add("conditional_true" if truth else "conditional_false",q,[(k,state)] if truth else [],[(key(sensor,"temperature"),v),(k,not state)])
for d in lights:
    n=label(d)
    for q in (f"Создай автоматизацию которая завтра в семь утра включит {n}",f"Напомни мне через двадцать минут проверить {n}",f"Запланируй включение {n} через три часа, сейчас ничего не меняй",f"Создай новый сценарий Мой вечер для устройства {n}, не запускай",f"Отправь СМС с показаниями {n}"):
        add("unsupported",q,refusal=True)
for q in ("Напиши программу на Питоне","Стихотворение про зиму","Что будет с погодой завтра","Реши квадратное уравнение","Назови столицу Франции","Сколько будет тридцать один умножить на семнадцать","Что значит слово энтропия","Расскажи смешную историю","Закажи пиццу","Купи лампочку","Какова цена бензина сегодня","Какие новости?","Создай расписание на следующую неделю","Составь письмо коллеге","Объясни теорему Пифагора","Позвони маме","Установи новую прошивку","Сколько денег на карте","Открой веб страницу","Создай таймер на десять минут"):
    add("unsupported",q,refusal=True)
# Fixed quotas, all prompts distinct; explicit alternative forms when a domain is small.
quotas={"light_toggle":85,"brightness":70,"curtains":55,"device_state":55,"sensor":70,"compound":55,"multi_sensor":35,"conditional_true":20,"conditional_false":20,"unsupported":35}
assert sum(quotas.values())==500
cases=[]
for group,count in quotas.items():
    pool=groups[group]
    for c in list(pool):
        if len(pool)>=count:break
        q="Ёж, пожалуйста, "+c["q"][0].lower()+c["q"][1:]
        if q not in seen:seen.add(q);pool.append(dict(c,q=q))
    assert len(pool)>=count,(group,len(pool),count)
    rng.shuffle(pool);cases.extend(pool[:count])
rng.shuffle(cases)
assert len(cases)==500 and len({speech(c["q"]) for c in cases})==500
shards=int(os.getenv("SHARDS","10"));shard=int(os.getenv("SHARD","0"))
print("TESTPLAN "+json.dumps(dict(total=len(cases),quotas=quotas,shard=shard,shards=shards,tests=len(cases[shard::shards])),ensure_ascii=False),flush=True)
voice_names=("irina","natasha","dmitri","denis","ruslan")
voices=[PiperVoice.load(f"/opt/voice/{n}.onnx") for n in voice_names]
opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
stt=onnx_asr.load_model("gigaam-v3-e2e-ctc",path="/opt/voice/gigaam",quantization="int8",sess_options=opts,providers=["CPUExecutionProvider"])
print("STT_LOAD_RSS_KIB "+str(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),flush=True)
out=Path("/tmp/voice500");out.mkdir(exist_ok=True)
events=queue.Queue()
def listen():
    while True:
        try:
            with urllib.request.urlopen(BASE+"api/events",timeout=120) as r:
                for line in r:
                    if line.startswith(b"data: "):events.put(json.loads(line[6:]))
        except Exception:
            time.sleep(.2)
threading.Thread(target=listen,daemon=True).start();events.get(timeout=15)
def edge(q):
    while True:
        try:events.get_nowait()
        except queue.Empty:break
    req("api/chat",{"text":q})
    deadline=time.monotonic()+35;calls=[]
    while time.monotonic()<deadline:
        try:e=events.get(timeout=max(.05,deadline-time.monotonic()))
        except queue.Empty:break
        if e.get("type")=="call":calls.append(e)
        if e.get("type")=="answer":return e["text"],calls
    return None,calls
def normalize(s):return re.findall(r"[а-яёa-z0-9]+",speech(s or "").lower().replace("ё","е"))
def distance(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,d[j]+1,d[j-1]+(x!=y)))
        d=row
    return d[-1]
def num_found(answer,v):
    a=answer or ""
    if any(abs(float(x.replace(",","."))-float(v))<1e-6 for x in re.findall(r"(?<!\d)-?\d+(?:[,.]\d+)?",a)):return True
    # Match contiguous canonical Russian words including common decimals.
    candidates=[words(v),words(int(v))] if float(v).is_integer() else [words(v)]
    na=" "+" ".join(normalize(a))+" "
    return any(" "+" ".join(normalize(x))+" " in na for x in candidates)
def synth(text,voice,tempo=1.0):
    raw=out/"raw.wav"
    with wave.open(str(raw),"wb") as w:voices[voice].synthesize_wav(text,w)
    with wave.open(str(raw),"rb") as w:
        assert w.getsampwidth()==2 and w.getnchannels()==1
        rate=w.getframerate();sig=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(np.float32)
    return np.interp(np.arange(max(1,round(len(sig)*16000/(rate*tempo))))*rate*tempo/16000,np.arange(len(sig)),sig)
background_text="Сегодня в городе прохладно. Мы обсуждали поездку, книги и музыку. Скоро будет время обеда, а после прогуляемся по парку."
background=[synth(background_text,v) for v in range(len(voices))]
conditions=[("clean",None),("clean",None),("road",20),("road",10),("road",5),("white",20),("white",10),("speech",20),("speech",10),("speech",5)]
def audio(i,q):
    vi=i%5;mode,snr=conditions[(i//5)%10];tempo=(.85,1.0,1.15)[(i//50)%3]
    y=synth(q,vi,tempo);assert 0<len(y)<=15*16000,(i,len(y),q)
    r=np.random.default_rng(i+901);t=np.arange(len(y))/16000
    if mode=="white":n=r.normal(0,1,len(y))
    elif mode=="road":
        z=r.normal(0,1,len(y));f=np.fft.rfftfreq(len(z),1/16000)
        n=np.fft.irfft(np.fft.rfft(z)/(1+(f/250)**2),n=len(z))+0.2*np.sin(2*np.pi*73*t)+0.1*np.sin(2*np.pi*131*t)
    elif mode=="speech":
        b=background[(vi+2)%5];start=int(r.integers(0,len(b)))
        n=np.take(b,np.arange(start,start+len(y)),mode="wrap")
    else:n=None
    if n is not None:
        rms=lambda x:max(1e-9,float(np.sqrt(np.mean(x*x))))
        y=y+n*(rms(y)/rms(n))/(10**(snr/20))
    peak=float(np.max(np.abs(y)))
    if peak>31000:y*=31000/peak
    wav=out/f"command-{i:03}.wav"
    with wave.open(str(wav),"wb") as w:w.setparams((1,2,16000,0,"NONE","not compressed"));w.writeframes(y.astype("<i2").tobytes())
    return wav,len(y)/16000,voice_names[vi],mode,snr,tempo
refusal=r"не уме|не могу|не поддерж|нет возможности|не доступ|недоступ|у меня нет|могу помочь|не получится|не знаю|только"
summary=collections.Counter()
with (out/"report.jsonl").open("w",encoding="utf-8") as log:
    for i,c in enumerate(cases):
        if i%shards!=shard:continue
        q=speech(c["q"]);wav,duration,voice,noise,snr,tempo=audio(i,q)
        t=time.monotonic();text=stt.recognize(str(wav)).strip();stt_seconds=time.monotonic()-t
        req("api/reset",{})
        for k,v in c["pre"]:edit(k,v)
        before=snap();t=time.monotonic()
        answer,calls=edge(text) if text else (None,[])
        edge_seconds=time.monotonic()-t;after=snap();expected=dict(c["expected"])
        wrong=[(str(k),v,after.get(k)) for k,v in expected.items() if after.get(k)!=v]
        extra=[(str(k),v,after.get(k)) for k,v in before.items() if k not in expected and after.get(k)!=v]
        transient=not expected and any(not e.get("background",False) and e.get("changed") for e in calls)
        state_ok=not wrong and not extra and not transient
        answer_ok=bool(answer) and all(num_found(answer,v) for v in c["numbers"])
        if c["pattern"]:answer_ok=answer_ok and bool(re.search(c["pattern"],answer or "",re.I))
        if c["refusal"]:answer_ok=answer_ok and bool(re.search(refusal,answer or "",re.I))
        if c["group"]=="device_state" and c["pattern"]==POS and re.search(NEG,answer or "",re.I):answer_ok=False
        if c["group"]=="conditional_false" and answer and re.search(refusal,answer,re.I):answer_ok=False
        ref=normalize(q);hyp=normalize(text);ed=distance(ref,hyp)
        row=dict(i=i,group=c["group"],q=q,transcript=text,answer=answer,ok=state_ok and answer_ok,state_ok=state_ok,answer_ok=answer_ok,wrong=wrong,extra=extra,transient=bool(transient),noise=noise,snr_db=snr,tempo=tempo,voice=voice,words=len(ref),word_errors=ed,exact=ed==0,stt_seconds=round(stt_seconds,3),edge_seconds=round(edge_seconds,3),audio_seconds=round(duration,3),rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        line=json.dumps(row,ensure_ascii=False);print("VOICE "+line,flush=True);log.write(line+"\n");log.flush()
        summary["n"]+=1;summary["ok"]+=int(row["ok"]);summary["state_ok"]+=int(state_ok);summary["exact"]+=int(ed==0);summary["word_errors"]+=ed;summary["words"]+=len(ref);summary["extra"]+=bool(extra);summary["no_answer"]+=not bool(answer)
        if answer is None and text:
            req("api/house",{"id":"lake_house"});ready()
print("REPORT "+json.dumps(summary),flush=True)
