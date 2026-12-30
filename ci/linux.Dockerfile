FROM docker.io/library/almalinux:9 AS tools
WORKDIR /build
COPY package.blood ./
COPY scripts/linux-build-deps.sh scripts/
RUN printf 'ipv4\nretry = 3\nretry-all-errors\n' > /root/.curlrc && /build/scripts/linux-build-deps.sh && dnf clean all

FROM tools AS media
COPY scripts/build-port-ffmpeg.sh scripts/
RUN scripts/build-port-ffmpeg.sh && rm -rf dist/ffmpeg-source
COPY scripts/build-speech.py scripts/
RUN mkdir -p bridges/speech && python3 scripts/build-speech.py

# Tests intentionally fetch missing file:// fixtures. Keep download retries in the setup layers.
RUN echo ipv4 > /root/.curlrc
