# Stage 1: build the dashboard (index.html) and the Telegram Mini App (tma.html).
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_API_URL=/api/v1
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# Stage 2: Caddy serves the static build, terminates HTTPS (automatic Let's Encrypt) and proxies
# /api and /ws to Django. Configuration: deploy/Caddyfile (mounted by docker-compose.prod.yml).
FROM caddy:2.10-alpine
COPY --from=build /app/dist /srv/app
