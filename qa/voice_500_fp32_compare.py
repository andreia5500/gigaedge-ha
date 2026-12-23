"""Paired FP32 versus INT8 Russian ASR on exactly the original recorded WAVs."""
import json,re,time,resource,sys
from pathlib import Path
import onnx_asr,onnxruntime as ort
from num2words import num2words
mode=sys.argv[1]
assert mode in ("fp32","int8")
opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
stt=onnx_asr.load_model("gigaam-v3-e2e-ctc",path="/opt/gigaam",quantization="int8" if mode=="int8" else None,sess_options=opts,providers=["CPUExecutionProvider"])
print("LOAD "+json.dumps(dict(mode=mode,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)),flush=True)
def speech(q):
    q=q.replace("%"," процентов ").replace("«","").replace("»","")
    return re.sub(r"(?<!\w)\d+(?:[,.]\d+)?",lambda m:num2words(int(m[0]),lang="ru") if m[0].isdigit() else num2words(float(m[0].replace(",",".")),lang="ru"),q)
def norm(s):return re.findall(r"[а-яёa-z0-9]+",speech(s or "").lower().replace("ё","е"))
def dist(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(row[-1]+1,d[j]+1,d[j-1]+(x!=y)))
        d=row
    return d[-1]
root=Path("/input/voice500")
rows=[json.loads(line) for line in (root/"report.jsonl").read_text().splitlines() if line.strip()]
assert len(rows)==50,len(rows)
for r in rows:
    i=r["i"];wav=root/f"command-{i:03}.wav";assert wav.is_file(),wav
    start=time.monotonic();text=stt.recognize(str(wav)).strip();elapsed=time.monotonic()-start
    ref=norm(r["q"]);err=dist(ref,norm(text))
    print("PAIR "+json.dumps(dict(i=i,mode=mode,q=r["q"],transcript=text,original_int8=r["transcript"],voice=r["voice"],noise=r["noise"],snr_db=r["snr_db"],group=r["group"],words=len(ref),word_errors=err,exact=err==0,seconds=round(elapsed,4),rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),ensure_ascii=False),flush=True)
