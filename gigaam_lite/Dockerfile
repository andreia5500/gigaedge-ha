FROM python:3.12-slim-bookworm
ENV HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir 'onnx-asr[cpu,hub]==0.13.0'
RUN HF_HUB_OFFLINE=0 python -c "from huggingface_hub import snapshot_download; snapshot_download('istupakov/gigaam-v3-onnx',local_dir='/opt/gigaam',allow_patterns=['v3_e2e_ctc.int8.onnx','v3_e2e_ctc.yaml','v3_e2e_ctc_vocab.txt','config.json'])"
COPY server.py /opt/server.py
LABEL io.hass.name="GigaAM Lite — Local Russian STT" io.hass.description="Offline Russian GigaAM INT8" io.hass.arch="amd64" io.hass.version="0.1.0-gigaam-lite" org.opencontainers.image.source="https://github.com/andreia5500/gigaedge-ha"
EXPOSE 10300
CMD ["python","/opt/server.py"]
