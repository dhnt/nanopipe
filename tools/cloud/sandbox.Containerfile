# Sandbox image for the pass-1 run: the stage sandbox (data/trajectories/Containerfile) plus Python, which
# the HumanEval, MBPP and RLVR code checks need. Built on the instance by tools/cloud/pass1.bsh with the
# instance's own Linux bashy binary next to this file; every container then runs with --network none.
FROM docker.io/library/debian:stable-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3 /usr/local/bin/python
COPY bashy /usr/local/bin/bashy
RUN chmod 0755 /usr/local/bin/bashy && bashy --version
