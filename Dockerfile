FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    ca-certificates \
    coreutils \
    curl \
    diffutils \
    file \
    findutils \
    gawk \
    grep \
    gzip \
    iproute2 \
    jq \
    procps \
    python3 \
    rsync \
    sed \
    tar \
    unzip \
    util-linux \
    zip \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root learner account and persistent /data directory
RUN useradd -m -s /bin/bash learner \
    && mkdir -p /opt/shell-playground /data \
    && chown -R learner:learner /opt/shell-playground /data

COPY --chown=learner:learner server.py start.sh /opt/shell-playground/
COPY --chown=learner:learner scripts /opt/shell-playground/scripts
COPY --chown=learner:learner data /opt/shell-playground/data
COPY --chown=learner:learner web /opt/shell-playground/web

RUN chmod +x /opt/shell-playground/start.sh /opt/shell-playground/scripts/init_lab_data.sh

USER learner
ENV HOME=/home/learner \
    LAB_DIR=/home/learner/lab \
    SHELL_PLAYGROUND_DATA=/data

RUN bash /opt/shell-playground/scripts/init_lab_data.sh "$LAB_DIR"

WORKDIR /home/learner/lab

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8765/api/lessons >/dev/null || exit 1

CMD ["bash", "-lc", "bash /opt/shell-playground/scripts/init_lab_data.sh \"$LAB_DIR\" && exec python3 /opt/shell-playground/server.py --host 0.0.0.0 --port 8765"]
