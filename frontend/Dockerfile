# syntax=docker/dockerfile:1.7
# BimaSetu frontend image: the Vite build served by an unprivileged nginx that
# also proxies /api and /ws to the backend (same origin, so the browser needs
# no CORS and microphone permission is asked once).
# Build from frontend/:  docker build -t bimasetu-frontend .

# ---- 1. Build the static bundle ---------------------------------------------
FROM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---- 2. Serve it -------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
# nginx renders /etc/nginx/templates/*.template with envsubst at start-up,
# replacing only variables that are set (here: BACKEND_URL).
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /src/dist /usr/share/nginx/html
ENV BACKEND_URL=http://backend:8000
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
