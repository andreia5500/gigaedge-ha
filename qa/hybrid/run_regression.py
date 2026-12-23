"""Reuse original stress/advanced generators and assertions, swap only query dispatch."""
import sys
from pathlib import Path
from router import Router
mode=sys.argv[1]
assert mode in ("stress","advanced")
src=Path(__file__).parent.parent.joinpath(mode+"_test.py").read_text()
insertion="""
def edge_query(text):
    global calls
    req("api/chat",{"text":text})
    answer=None;calls=[];deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        try:ev=events.get(timeout=max(.05,deadline-time.monotonic()))
        except queue.Empty:break
        if ev.get("type")=="call":calls.append(ev)
        elif ev.get("type")=="answer":answer=ev["text"];break
    return answer
router=Router(scene["devices"],snap,edit,edge_query)
"""
marker="summary=collections.defaultdict(collections.Counter)"
assert src.count(marker)==1
src=src.replace(marker,insertion+"\n"+marker)
if mode=="stress":
    first=src.index('    req("api/chat",{"text":c["q"]})')
    last=src.index("    after=snap();expected=",first)
    src=src[:first]+'    calls=[];answer,route=router.ask(c["q"])\n'+src[last:]
    src=src.replace('row=dict(i=idx,group=c["group"]','row=dict(route=route,i=idx,group=c["group"]')
else:
    first=src.index('        start=time.monotonic(); req("api/chat"')
    last=src.index("        after=snap();exp=",first)
    src=src[:first]+'        start=time.monotonic();calls=[];answer,route=router.ask(s["q"])\n'+src[last:]
    src=src.replace('row=dict(i=qi,group=c["group"]','row=dict(route=route,i=qi,group=c["group"]')
assert "answer,route=router.ask" in src and "row=dict(route=route" in src
exec(compile(src,mode+"_hybrid.py","exec"),globals())
