import json
import time
import urllib.request

BASE = 'http://127.0.0.1:8099/'

def request(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(BASE + path, data=body, headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=5) as res:
        return json.load(res)

def wait_for(predicate, seconds=100):
    end = time.monotonic() + seconds
    last = None
    while time.monotonic() < end:
        try:
            value = predicate()
            if value: return value
        except Exception as exc:
            last = exc
        time.sleep(1)
    raise RuntimeError(f'Smoke test timed out: {last}')

def bedroom_light():
    scene = request('api/scene')
    device = next(d for d in scene['devices'] if d['name'] == 'Свет в спальне')
    return next(p['value'] for p in device['parameters'] if p['name']=='on_off')

wait_for(lambda: request('api/scene')['assistant']['ready'])
assert bedroom_light() is False, 'Initial virtual lamp must be off'
request('api/chat', {'text':'Включи свет в спальне'})
wait_for(lambda: bedroom_light() is True, 40)
request('api/chat', {'text':'Выключи свет в спальне'})
wait_for(lambda: bedroom_light() is False, 40)
print('PASS: offline model started and switched the simulated bedroom light on and off')
