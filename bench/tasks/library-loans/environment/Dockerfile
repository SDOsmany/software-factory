# Identical base image for every task and both arms. Keep it boring: the arms
# install their own tooling on top of this.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git procps python3 python3-pip python3-venv python3-pytest \
    && rm -rf /var/lib/apt/lists/*
RUN git config --global user.email dev@example.invalid \
    && git config --global user.name dev \
    && git config --global init.defaultBranch main
WORKDIR /app
RUN git init -q && git commit -q --allow-empty -m "initial commit"
