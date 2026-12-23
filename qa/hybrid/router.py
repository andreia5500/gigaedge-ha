"""HassIL-first router for the isolated virtual house. No Home Assistant credentials or API."""
from collections import Counter
import re
from pathlib import Path
import yaml
from hassil import Intents, recognize

class Router:
    def __init__(self, devices, snapshot, edit, fallback):
        self.devices=devices
        self.snapshot=snapshot
        self.edit=edit
        self.fallback=fallback
        data=yaml.safe_load(Path(__file__).with_name("ru.yaml").read_text())
        def names(items):
            counts=Counter(d["name"].casefold() for d in items)
            return [{"in":d["name"],"out":d["device_id"]} for d in items if counts[d["name"].casefold()]==1]
        lights=[d for d in devices if d["domain"]=="light"]
        sensors=[d for d in devices if d["domain"]=="sensor" and any(p["name"]=="temperature" for p in d["parameters"])]
        data["lists"]={"lamp":{"values":names(lights)}, "sensor":{"values":names(sensors)}}
        self.intents=Intents.from_dict(data)
    def ask(self,text):
        # Do not locally interpret a negation, exception or delayed command as a simple action.
        result=recognize(text,self.intents)
        if result is None:
            return self.fallback(text),"edge"
        target=result.entities["target"].value
        intent=result.intent.name
        before=self.snapshot()
        if intent=="Temperature":
            key=(target,"temperature")
            if key not in before:return self.fallback(text),"edge"
            return f"Температура: {before[key]} °C","hassil"
        if intent in ("LightOn","LightOff"):
            key=(target,"on_off"); value=intent=="LightOn"
            if key not in before:return self.fallback(text),"edge"
            self.edit(key,value)
            assert self.snapshot()[key]==value
            return ("Включено" if value else "Выключено"),"hassil"
        return self.fallback(text),"edge"
