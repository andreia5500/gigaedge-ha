FROM ghcr.io/andreia5500/gigaedge-ha-amd64@sha256:609afb20deaaf3e357d9e7f38e7e970ff0dbaf5d40b6b90f8f7c183be0d92807
WORKDIR /opt/giga/sdk/example/offline_assistant/virtual_house
COPY mirror.py mirror_bootstrap.py ./
LABEL io.hass.name="GigaEdge Private Mirror" io.hass.description="Virtual offline mirror only" io.hass.arch="amd64" io.hass.version="0.1.0"
CMD ["python3", "mirror_bootstrap.py", "--host", "0.0.0.0", "--port", "8099", "--house", "mirror_001", "--", "/opt/giga/sdk/build/offline_assistant/offline_assistant_demo", "--text", "--mute", "--ha-url", "http://127.0.0.1:8099/api/mcp/assist", "/opt/giga/sdk/example/offline_assistant/model"]
