FROM python:3.14-alpine as base
FROM base as builder
RUN apk add build-base
RUN apk update
RUN mkdir /install
WORKDIR /install
COPY requirement.txt /requirement.txt
RUN pip install --prefix=/install -r /requirement.txt
FROM base
RUN apk add --no-cache bind-tools curl iproute2 netcat-openbsd openssl nmap nmap-scripts docker-cli wireguard-tools iptables iptables-legacy tcpdump
COPY --from=builder /install /usr/local
RUN mkdir -p /app/agent
ENV PYTHONPATH=/app
COPY agent /app/agent
COPY ostorlab.yaml /app/agent/ostorlab.yaml
WORKDIR /app
CMD ["python", "/app/agent/debug_agent.py"]
