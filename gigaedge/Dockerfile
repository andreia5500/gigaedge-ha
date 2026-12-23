FROM ubuntu:24.04 AS build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git gcc g++ make ninja-build cmake python3 python3-venv perl pkg-config curl patch unzip xz-utils libasound2-dev libssl-dev libcurl4-openssl-dev zlib1g-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/giga
ARG SDK_REV=2b6ffad3c4f07be7a1447f267c1e12009698c6eb
RUN git clone https://github.com/salute-developers/giga-edge-sdk.git sdk && cd sdk && git checkout --detach "$SDK_REV"
WORKDIR /opt/giga/sdk
RUN ./tools/scripts/build_giga_edge.sh --target-os linux_x86_64 --preset offline_assistant --jobs 2 --skip-tests --llama-cpp-preset portable \
 && cmake -S example/offline_assistant -B build/offline_assistant -DCMAKE_BUILD_TYPE=Release -DGIGA_EDGE_DEPS_BUILD=/opt/giga/sdk/build_linux_x86_64 -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
 && cmake --build build/offline_assistant -j2 --target offline_assistant_demo
RUN python3 -m venv /opt/hf && /opt/hf/bin/pip install --no-cache-dir 'huggingface_hub==2.8.0' \
 && /opt/hf/bin/hf download ai-sage/GigaEdge-LLM --include 'function_calling/*' --local-dir example/offline_assistant/model \
 && /opt/hf/bin/hf download ai-sage/GigaEdge-Models --include '*/*' --local-dir example/offline_assistant/model \
 && rm -rf example/offline_assistant/model/.cache
FROM node:22-bookworm AS web
WORKDIR /web
COPY --from=build /opt/giga/sdk/example/offline_assistant/virtual_house/web/ ./
RUN npm ci && npm run build
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates libasound2t64 libgomp1 libatomic1 libstdc++6 libcurl4t64 libssl3t64 zlib1g && rm -rf /var/lib/apt/lists/*
ENV LD_LIBRARY_PATH=/opt/giga/sdk/build_linux_x86_64/install/lib:/opt/giga/sdk/build_linux_x86_64/install/lib64:/opt/giga/sdk/build_linux_x86_64/install/lib/x86_64-linux-gnu
ENV NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost OMP_NUM_THREADS=2
LABEL io.hass.name="GigaEdge Offline Pilot" io.hass.description="Offline model in a virtual house" io.hass.arch="amd64" io.hass.version="0.1.0" org.opencontainers.image.source="https://github.com/andreia5500/gigaedge-ha"
COPY --from=build /opt/giga/sdk/build_linux_x86_64/install /opt/giga/sdk/build_linux_x86_64/install
COPY --from=build /opt/giga/sdk/build/offline_assistant/offline_assistant_demo /opt/giga/sdk/build/offline_assistant/offline_assistant_demo
COPY --from=build /opt/giga/sdk/example/offline_assistant/model /opt/giga/sdk/example/offline_assistant/model
COPY --from=build /opt/giga/sdk/example/offline_assistant/virtual_house/ /opt/giga/sdk/example/offline_assistant/virtual_house/
COPY --from=web /web/dist /opt/giga/sdk/example/offline_assistant/virtual_house/web/dist
COPY --from=build /opt/giga/sdk/LICENSE /opt/giga/LICENSE
RUN ldd /opt/giga/sdk/build/offline_assistant/offline_assistant_demo > /tmp/linked.txt && cat /tmp/linked.txt && ! grep -q 'not found' /tmp/linked.txt
WORKDIR /opt/giga/sdk/example/offline_assistant/virtual_house
EXPOSE 8099
CMD ["python3", "house.py", "--host", "0.0.0.0", "--port", "8099", "--", "/opt/giga/sdk/build/offline_assistant/offline_assistant_demo", "--text", "--mute", "--ha-url", "http://127.0.0.1:8099/api/mcp/assist", "/opt/giga/sdk/example/offline_assistant/model"]
