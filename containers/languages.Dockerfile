FROM node:24-bookworm-slim AS nodejs
FROM golang:1.24-bookworm AS golang
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jdk-headless junit5 && rm -rf /var/lib/apt/lists/*
COPY --from=nodejs /usr/local/bin/node /usr/local/bin/node
COPY --from=golang /usr/local/go /usr/local/go
ENV PATH="/usr/local/go/bin:${PATH}" GOPROXY=off GOTOOLCHAIN=local CGO_ENABLED=0 GOMAXPROCS=2 GOWORK=off
USER 65534:65534
WORKDIR /tmp
