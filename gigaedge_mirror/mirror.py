#!/usr/bin/env python3
"""Read-only inventory import into isolated virtual GigaEdge. Never contacts HA."""
import collections
import json
import math
import os
import re
from pathlib import Path

MAX_SCENE=24
MAX_RECORDS=2000
MAX_INPUT=10*1024*1024
ATTRS=("device_class","unit_of_measurement","brightness","brightness_pct","rgb_color",
       "color_temp_kelvin","current_temperature","temperature_unit","temperature",
       "humidity","current_position","volume_level","is_volume_muted","battery_level")
INVALID={"unknown","unavailable","none","null",""}
BOOL={"on":True,"off":False}

def read_inventory(path):
    path=Path(path)
    if path.stat().st_size>MAX_INPUT:raise ValueError("inventory too large")
    flags=os.O_RDONLY | getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(path,flags),"r",encoding="utf-8") as f:
        rows=[json.loads(line) for line in f if line.strip()]
    if not 0<len(rows)<=MAX_RECORDS:raise ValueError("inventory size invalid")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or not all(k in r for k in ("entity_id","name","domain","area","state","attributes")):
            raise ValueError("invalid inventory record shape")
        eid=r["entity_id"]
        if not isinstance(eid,str) or not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+",eid) or eid in seen or eid.split(".",1)[0]!=r["domain"]:
            raise ValueError("invalid or duplicate inventory entity id")
        if not isinstance(r["name"],str) or not r["name"] or not isinstance(r["state"],str) or r["area"] is not None and not isinstance(r["area"],str) or not isinstance(r["attributes"],dict):
            raise ValueError("invalid inventory record fields")
        seen.add(eid)
    return rows

def select_attrs(attrs):
    """Only UI/state attributes: do not copy credentials, URLs or unrelated metadata."""
    return {k:v for k,v in attrs.items() if k in ATTRS and (v is None or isinstance(v,(str,bool,int,float)) or (k=="rgb_color" and isinstance(v,list) and len(v)==3 and all(isinstance(z,int) for z in v)))}

def make_device(r,h):
    domain=r["domain"];state=r["state"];raw=state.casefold();attrs=select_attrs(r["attributes"])
    cls=attrs.get("device_class");v={};snapshot_only=False
    def put(k,x,scale=1):
        try:
            if x is None or isinstance(x,bool):return
            x=float(x)*scale
            if not math.isfinite(x):return
            if h.PARAMS[k]["data_type"]=="INTEGER":x=round(x)
            h.check(k,x);v[k]=x
        except (ValueError,TypeError,KeyError,OverflowError):pass
    if raw in INVALID:snapshot_only=True
    elif domain=="light" and raw in BOOL:
        v["on_off"]=BOOL[raw]
        if "brightness_pct" in attrs:put("light_brightness",attrs["brightness_pct"])
        elif "brightness" in attrs:put("light_brightness",attrs["brightness"],100/255)
        ker=attrs.get("color_temp_kelvin")
        if isinstance(ker,(int,float)) and not isinstance(ker,bool) and 2700<=ker<=6500:
            put("light_colour_temp",(ker-2700)*100/3800)
        rgb=attrs.get("rgb_color")
        if isinstance(rgb,list) and len(rgb)==3 and all(isinstance(z,int) and 0<=z<=255 for z in rgb):v["light_colour"]=";".join(map(str,rgb))
    elif domain in ("switch","fan","humidifier") and raw in BOOL:
        v["on_off"]=BOOL[raw]
        if domain=="humidifier":put("hvac_humidity_set",attrs.get("humidity"))
    elif domain=="climate" and raw in ("off","heat","cool","auto","fan_only","dry","heat_cool"):
        v["on_off"]=raw!="off"
        put("temperature",attrs.get("current_temperature"))
        put("hvac_temp_set",attrs.get("temperature"))
    elif domain=="cover" and raw in ("open","closed","opening","closing"):
        # Never infer position from state; a cover may be partly open.
        put("open_percentage",attrs.get("current_position"))
        snapshot_only="open_percentage" not in v
    elif domain=="valve" and raw in ("open","closed"):
        v["open_set"]="open" if raw=="open" else "close"
    elif domain=="media_player" and raw in ("off","on","playing","paused","idle","standby"):
        # Only explicit on/off are writeable; don't infer an electrical on-state from idle/standby.
        if raw in BOOL:v["on_off"]=BOOL[raw]
        put("volume_int",attrs.get("volume_level"),100)
        if isinstance(attrs.get("is_volume_muted"),bool):v["mute"]=attrs["is_volume_muted"]
        snapshot_only="on_off" not in v
    elif domain=="vacuum" and raw in ("cleaning","docked"):
        v["on_off"]=raw=="cleaning";put("battery_percentage",attrs.get("battery_level"))
    elif domain=="sensor":
        snapshot_only=True
        if cls in ("temperature","humidity"):
            # Unsupported unit or out-of-model range stays raw, not clamped.
            unit=attrs.get("unit_of_measurement")
            if (cls=="temperature" and unit in ("°C","C","℃")) or (cls=="humidity" and unit=="%"):
                put(cls,state)
    elif domain=="binary_sensor" and cls in h.BINARY_SENSORS and raw in BOOL:
        snapshot_only=True;v[h.BINARY_SENSORS[cls][1]]=BOOL[raw]
    else:snapshot_only=True
    if not v:snapshot_only=True;v={"snapshot_state":state}
    # Device class is used only if original upstream supports it; preserve actual in raw attributes.
    out=dict(domain=domain,name=r["name"],area=r["area"] or "Без области",source_area=r["area"],
             source_entity_id=r["entity_id"],mirror=True,snapshot_only=snapshot_only,
             raw_state=state,raw_attributes=attrs,values=v,facing="+z")
    if cls is not None:out["device_class"]=cls
    if domain=="climate" and raw!="off" and not snapshot_only:out["hvac_mode"]=raw
    return out

def partition(rows):
    by_area=collections.defaultdict(list)
    for r in rows:by_area[r["area"] or "Без области"].append(r)
    full=[];tails=[]
    for area in sorted(by_area,key=lambda x:(x=="Без области",x.casefold())):
        bucket=sorted(by_area[area],key=lambda r:(r["domain"],r["entity_id"]))
        for i in range(0,len(bucket),MAX_SCENE):
            part=bucket[i:i+MAX_SCENE]
            if len(part)==MAX_SCENE:full.append(part)
            else:tails.append(part)
    # First-fit pack small area tails; all records stay unique.
    for part in sorted(tails,key=len,reverse=True):
        target=next((x for x in full if len(x)+len(part)<=MAX_SCENE),None)
        if target is None:full.append(list(part))
        else:target.extend(part)
    assert sum(map(len,full))==len(rows) and all(0<len(p)<=MAX_SCENE for p in full)
    return full

def scene_doc(rows,index,h):
    devices=[make_device(r,h) for r in rows]
    by_area=collections.defaultdict(list)
    for d in devices:by_area[d["area"]].append(d)
    rooms=[]
    for ri,(area,ds) in enumerate(by_area.items()):
        cols=min(6,max(2,math.ceil(math.sqrt(len(ds)))))
        lines=math.ceil(len(ds)/cols)
        width=max(5.0,cols*1.35);depth=max(4.0,lines*1.35)
        x=(ri%3)*12.;z=(ri//3)*12.
        rooms.append(dict(name=area,x=x,z=z,w=width,d=depth,floor="#748185"))
        for j,d in enumerate(ds):d["pos"]=[x-width/2+.75+(j%cols)*1.35,0,z-depth/2+.75+(j//cols)*1.35]
    return dict(name=f"Зеркало HA · {index:03d} · {len(devices)}",rooms=rooms,
                assistant=dict(area=rooms[0]["name"],pos=[rooms[0]["x"],.465,rooms[0]["z"]]),
                devices=devices,scenarios=[])

def generate(inventory,outdir,h):
    rows=read_inventory(inventory);out=Path(outdir);out.mkdir(parents=True,exist_ok=True)
    # Only remove files made by this generator. No writes to source /share.
    for p in out.glob("mirror_*.json"):p.unlink()
    stats=collections.Counter();parts=partition(rows)
    for i,rs in enumerate(parts,1):
        scene=scene_doc(rs,i,h)
        for d in scene["devices"]:stats["snapshot_only" if d["snapshot_only"] else "virtual_writeable"]+=1
        path=out/f"mirror_{i:03}.json";tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(scene,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        tmp.chmod(0o600);tmp.replace(path)
    assert sum(stats.values())==len(rows)
    return dict(records=len(rows),unique_ids=len({r["entity_id"] for r in rows}),scenes=len(parts),max_scene=max(map(len,parts)),unknown_or_unavailable=sum(r["state"].casefold() in INVALID for r in rows),**stats)

def patch(h):
    if getattr(h,"_mirror_patched",False):return
    h._mirror_patched=True
    old_category,old_check,old_entity,old_intent=h.category,h.check,h.entity,h.intent
    old_context,old_steps,old_edit=h.House.context,h.House.steps,h.House.edit
    h.PARAMS["snapshot_state"]={"data_type":"STRING","read_only":True}
    # Some real lights report only on/off. Keep only observed fields and reject other virtual writes.
    h.DOMAIN_PARAMS=dict(h.DOMAIN_PARAMS);h.DOMAIN_PARAMS.pop("light",None)
    def category(spec):
        if not spec.get("mirror"):return old_category(spec)
        try:return old_category(spec)
        except (KeyError,TypeError):return "sensor_temp"  # neutral visual icon, actual domain preserved
    def check(parameter,value):
        if parameter=="snapshot_state":
            if isinstance(value,str):return value
            raise ValueError("snapshot state must be a string")
        return old_check(parameter,value)
    def entity(spec,values):
        if not spec.get("mirror"):return old_entity(spec,values)
        raw=spec["raw_state"];attrs=dict(spec["raw_attributes"])
        if spec["snapshot_only"] or values==spec["values"]:return raw,attrs
        d=spec["domain"];state=raw
        if "on_off" in values:
            state="on" if values["on_off"] else "off"
            if d=="climate" and values["on_off"]:state=spec.get("hvac_mode","on")
            if d=="vacuum":state="cleaning" if values["on_off"] else "docked"
        if d=="light":
            if not values.get("on_off"):
                for k in ("brightness","brightness_pct","rgb_color","color_temp_kelvin"):attrs.pop(k,None)
            else:
                if "light_brightness" in values:
                    attrs["brightness_pct"]=values["light_brightness"];attrs["brightness"]=round(values["light_brightness"]*255/100)
                if "light_colour" in values and values["light_colour"]:attrs["rgb_color"]=list(map(int,values["light_colour"].split(";")))
                if "light_colour_temp" in values:attrs["color_temp_kelvin"]=round(2700+values["light_colour_temp"]*38)
        elif d=="cover" and "open_percentage" in values:
            attrs["current_position"]=values["open_percentage"];state="open" if values["open_percentage"] else "closed"
        elif d=="valve" and "open_set" in values:state="open" if values["open_set"]=="open" else "closed"
        elif d=="climate":
            if "temperature" in values:attrs["current_temperature"]=values["temperature"]
            if "hvac_temp_set" in values:attrs["temperature"]=values["hvac_temp_set"]
        elif d=="humidifier" and "hvac_humidity_set" in values:attrs["humidity"]=values["hvac_humidity_set"]
        elif d=="media_player":
            if "volume_int" in values:attrs["volume_level"]=values["volume_int"]/100
            if "mute" in values:attrs["is_volume_muted"]=values["mute"]
        return state,attrs
    def intent(tool,spec,values,arguments):
        if spec.get("mirror") and spec["snapshot_only"]:raise ValueError("read-only snapshot; virtual write denied")
        result=old_intent(tool,spec,values,arguments)
        if spec.get("mirror"):
            if any(k not in values or h.PARAMS[k].get("read_only") for k in result):raise ValueError("virtual capability not present in snapshot")
            if "light_colour_temp" in result and "light_colour" not in values:raise ValueError("virtual capability not present in snapshot")
            # No invented default HVAC mode for a previously off climate.
            if spec["domain"]=="climate" and (result.get("on_off") is True or ("hvac_temp_set" in result and not values.get("on_off"))) and "hvac_mode" not in spec:raise ValueError("unknown HVAC mode; snapshot only for turn-on")
        return result
    def safe_scalar(v):
        # Do not let a multiline name/state inject YAML rows into the model context.
        if isinstance(v,str) and any(c in v for c in "\r\n\t"):return json.dumps(v,ensure_ascii=False)
        return h.yaml_scalar(v)
    def context(self,devices=None):
        items=self.entities() if devices is None else devices
        if not any(d.get("mirror") for d in items):return old_context(self,items)
        lines=[]
        for d in items:
            if not d.get("mirror"):continue
            state,attrs=entity(d,self.values[d["device_id"]])
            lines.extend([f"- names: {safe_scalar(d['name'])}",f"  domain: {d['domain']}",
                          f"  state: {safe_scalar(state)}",f"  areas: {safe_scalar(d['area'])}"])
            if attrs:
                lines.append("  attributes:")
                lines.extend(f"    {k}: {safe_scalar(v)}".rstrip() for k,v in attrs.items())
        return h.CONTEXT_HEAD+"".join(x+"\n" for x in lines)
    def steps(self,tool,target,arguments):
        if target.get("mirror") and target["snapshot_only"]:raise ValueError("read-only snapshot; virtual write denied")
        return old_steps(self,tool,target,arguments)
    def edit(self,device_id,parameter,value):
        d=self.devices.get(device_id,{})
        if d.get("mirror") and (d.get("snapshot_only") or h.PARAMS.get(parameter,{}).get("read_only")):raise ValueError("read-only snapshot; virtual write denied")
        if d.get("mirror") and parameter=="light_colour_temp" and "light_colour" not in self.values.get(device_id,{}):raise ValueError("virtual capability not present in snapshot")
        if d.get("mirror") and d.get("domain")=="climate" and "hvac_mode" not in d and ((parameter=="on_off" and value is True) or (parameter=="hvac_temp_set" and not self.values[device_id].get("on_off"))):raise ValueError("unknown HVAC mode; virtual write denied")
        return old_edit(self,device_id,parameter,value)
    h.category,h.check,h.entity,h.intent=category,check,entity,intent
    h.House.context,h.House.steps,h.House.edit=context,steps,edit
