"""Synthetic only. Verify private mirror isolation and partial capabilities."""
import copy
import hashlib
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,"/opt/giga/sdk/example/offline_assistant/virtual_house")
import house, mirror

def record(eid,name,state,area="Test area",**attrs):
    return dict(entity_id=eid,domain=eid.split(".")[0],name=name,state=state,area=area,attributes=attrs)
rows=[
 record("sensor.power","Synthetic power","123.4",unit_of_measurement="W",device_class="power",dummy_secret="MUST_NOT_COPY"),
 record("light.partial","Synthetic light","off"),
 record("light.missing","Synthetic unavailable light","unavailable",brightness=100),
 record("sensor.extreme","Synthetic temperature","-42.5",device_class="temperature",unit_of_measurement="°C"),
 record("cover.partial","Synthetic cover","open"),
 record("climate.mode","Synthetic heater","off",current_temperature=19,temperature=22),
 record("switch.normal","Synthetic switch","on"),
 record("input_number.setpoint","Synthetic setpoint","42",area=None,unit_of_measurement="°C"),
 record("script.demo","Synthetic script","off"),
 record("scene.demo","Synthetic scene","2020-01-01T00:00:00+00:00"),
 record("binary_sensor.door","Synthetic contact","off",device_class="door"),
 record("sensor.humidity","Synthetic humidity","52",device_class="humidity",unit_of_measurement="%"),
 record("cover.normal","Synthetic working cover","closed",current_position=0),
 record("light.full","Synthetic RGB light","on",brightness=150,rgb_color=[10,20,30],color_temp_kelvin=3500),
]
rows += [record(f"sensor.filler_{i}",f"Synthetic filler {i}",str(i),area=f"Synthetic room {i%3}",unit_of_measurement="V") for i in range(52)]
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp())
root.mkdir(parents=True,exist_ok=True)
inventory=root/"inventory.ndjson";inventory.write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf-8")
before=hashlib.sha256(inventory.read_bytes()).hexdigest()
mirror.patch(house)
out=root/"houses";stats=mirror.generate(inventory,out,house)
h=house.House(out,"mirror_001")
assert len(rows)==stats["records"]==stats["unique_ids"]
all_devices=[d for s in h.houses.values() for d in s["devices"].values()]
assert len(all_devices)==len({d["source_entity_id"] for d in all_devices})==len(rows)
assert all(0<len(s["devices"])<=24 for s in h.houses.values())
assert all({d["source_entity_id"]:d["raw_state"] for d in all_devices}[r["entity_id"]]==r["state"] for r in rows)
assert hashlib.sha256(inventory.read_bytes()).hexdigest()==before
assert "MUST_NOT_COPY" not in "".join(p.read_text() for p in out.glob("*.json"))
def locate(id):
    for k,s in h.houses.items():
        for d in s["devices"].values():
            if d["source_entity_id"]==id:h.switch(k);return d
    raise AssertionError(id)
def deny(f):
    try:f()
    except ValueError:return
    raise AssertionError("unexpected virtual write")
def values(d):return h.values[d["device_id"]]
def call(tool,d,**kw):return h.call(tool,dict(name=d["name"],**kw))
d=locate("sensor.power");assert d["snapshot_only"]
assert house.entity(d,values(d))==("123.4",{"device_class":"power","unit_of_measurement":"W"})
deny(lambda:call("intent__HassTurnOn",d));deny(lambda:h.edit(d["device_id"],"snapshot_state","new"))
d=locate("light.missing");assert d["snapshot_only"] and values(d)=={"snapshot_state":"unavailable"}
assert house.entity(d,values(d))[0]=="unavailable";deny(lambda:call("intent__HassTurnOn",d))
d=locate("light.partial");assert values(d)=={"on_off":False}
call("intent__HassTurnOn",d);assert values(d)=={"on_off":True}
deny(lambda:call("light__HassLightSet",d,brightness=50));assert values(d)=={"on_off":True}
d=locate("climate.mode");deny(lambda:call("intent__HassTurnOn",d));deny(lambda:call("climate__HassClimateSetTemperature",d,temperature=25));deny(lambda:h.edit(d["device_id"],"on_off",True))
d=locate("cover.partial");assert d["snapshot_only"];deny(lambda:call("intent__HassTurnOff",d))
d=locate("cover.normal");call("intent__HassSetPosition",d,position=40);assert values(d)["open_percentage"]==40
d=locate("sensor.extreme");assert house.entity(d,values(d))[0]=="-42.5"
d=locate("script.demo");assert d["snapshot_only"];deny(lambda:call("intent__HassTurnOn",d))
d=locate("scene.demo");assert "2020-01-01" in h.context([d]);deny(lambda:call("intent__HassTurnOn",d))
d=locate("input_number.setpoint");assert d["source_area"] is None and d["area"]=="Без области"
assert "42" in h.context([d]);deny(lambda:call("intent__HassTurnOn",d))
assert hashlib.sha256(inventory.read_bytes()).hexdigest()==before
print("SYNTHETIC MIRROR PASS "+json.dumps(stats),flush=True)
