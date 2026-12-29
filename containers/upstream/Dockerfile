FROM node:20.18.0-bookworm
WORKDIR /opt/akuma
COPY package.json package-lock.json ./
RUN git config --global url."https://github.com/".insteadOf "ssh://git@github.com/" && npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund --fetch-retries=1
COPY compile.cjs /opt/compile.cjs
USER 65534:65534
