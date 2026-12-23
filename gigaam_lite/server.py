"""Local-only bounded Wyoming STT for short Russian PCM16 clips."""
import json,socketserver,wave,tempfile,os,resource,time
import onnx_asr,onnxruntime as ort
opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1
model=onnx_asr.load_model("gigaam-v3-e2e-ctc",path="/opt/gigaam",quantization="int8",sess_options=opt,providers=["CPUExecutionProvider"])
print("READY GigaAM v3 E2E CTC int8; peak RSS KiB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
FMT={"rate":16000,"width":2,"channels":1}
def send(w,typ,data=None):
    data=data or {};b=json.dumps(data,ensure_ascii=False).encode()
    w.write(json.dumps({"type":typ,"data_length":len(b),"payload_length":0}).encode()+b"\n"+b);w.flush()
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(20); pcm=bytearray(); started=False
        try:
            while True:
                line=self.rfile.readline(4097)
                if not line:return
                if len(line)>4096:raise ValueError("header exceeds limit")
                h=json.loads(line); dl=int(h.get("data_length",0));pl=int(h.get("payload_length",0))
                if not 0<=dl<=8192 or not 0<=pl<=32768:raise ValueError("frame exceeds limit")
                d=json.loads(self.rfile.read(dl)) if dl else h.get("data",{})
                p=self.rfile.read(pl) if pl else b""
                if len(p)!=pl:raise ValueError("truncated")
                typ=h.get("type")
                if typ=="describe":
                    info={"asr":[{"name":"gigaam-lite","description":"GigaAM local Russian STT INT8","attribution":{"name":"Sber / onnx-asr","url":"https://github.com/salute-developers/GigaAM"},"installed":True,"version":"0.1.0","models":[{"name":"gigaam-v3-e2e-ctc-int8","description":"Russian","attribution":{"name":"Sber","url":"https://github.com/salute-developers/GigaAM"},"installed":True,"languages":["ru"]}]}]}
                    send(self.wfile,"info",info);return
                elif typ=="transcribe":
                    if d.get("language") not in (None,"ru","ru-RU"):raise ValueError("Russian only")
                elif typ=="audio-start":
                    if any(d.get(k)!=v for k,v in FMT.items()):raise ValueError("PCM16 mono 16kHz only")
                    pcm=bytearray();started=True
                elif typ=="audio-chunk":
                    if not started or any(d.get(k)!=v for k,v in FMT.items()) or len(pcm)+len(p)>480000:raise ValueError("invalid or long audio")
                    pcm.extend(p)
                elif typ=="audio-stop":
                    if not started or len(pcm)<3200 or len(pcm)%2:raise ValueError("no valid audio")
                    t=time.monotonic()
                    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                        with wave.open(f.name,"wb") as w:
                            w.setparams((1,2,16000,0,"NONE","not compressed"));w.writeframes(pcm)
                        text=model.recognize(f.name).strip()
                    send(self.wfile,"transcript",{"text":text[:500]})
                    print("STT duration {:.3f}s; peak RSS {} KiB".format(time.monotonic()-t,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),flush=True);return
        except (ValueError,TypeError,KeyError,TimeoutError,ConnectionError,OSError) as exc:
            try:send(self.wfile,"error",{"text":"Invalid or incomplete audio"})
            except OSError:pass
            print("Rejected request",type(exc).__name__,flush=True)
        except Exception as exc:
            try:send(self.wfile,"error",{"text":"Local ASR error"})
            except OSError:pass
            print("ASR error",type(exc).__name__,flush=True)
class Server(socketserver.TCPServer):allow_reuse_address=True
with Server(("0.0.0.0",10300),Handler) as server:server.serve_forever()
