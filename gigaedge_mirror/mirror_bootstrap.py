#!/usr/bin/env python3
"""Start a virtual-only mirror; fail closed if the private source is unavailable."""
import json
import os
import sys
import house
import mirror
source="/share/gigaedge_mirror/inventory.ndjson"
# No HA API token or service access. Original assistant URL is loopback in CMD.
for name in ("SUPERVISOR_TOKEN","HASSIO_TOKEN","HA_TOKEN","HOME_ASSISTANT_TOKEN"):
    os.environ.pop(name,None)
os.environ["GIGA_EDGE_HA_TOKEN"]="virtual-house"
try:
    mirror.patch(house)
    stats=mirror.generate(source,house.HERE/"houses",house)
except Exception as error:
    # Never print source values or names to logs, even on invalid input.
    print("Mirror import failed: "+type(error).__name__,file=sys.stderr,flush=True)
    raise SystemExit(2)
print("Private mirror loaded: "+json.dumps(stats),flush=True)
house.main()
