FROM node:22-alpine3.25@sha256:2dcba0c1231f6aeb65339ab6c76a46f4c1e5f697de5a48243abdcbf50edbc498 AS base
# Use the supported npm toolchain for construction only.
RUN npm install --global npm@12.2.3 --ignore-scripts --no-audit --no-fund

FROM base AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM dependencies AS builder
COPY . .
ARG NEXT_PUBLIC_AUTH_API_URL=/api/auth
ARG NEXT_PUBLIC_TASK_API_URL=/api/task
ENV NEXT_PUBLIC_AUTH_API_URL=$NEXT_PUBLIC_AUTH_API_URL NEXT_PUBLIC_TASK_API_URL=$NEXT_PUBLIC_TASK_API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run lint && npm run build && node docker/prepare-runtime.cjs

# Standalone output needs Node, not npm or Yarn. Start from a clean Alpine
# image so build tools never enter a published runtime layer. Keep Alpine's
# package database and all application package metadata intact for Trivy.
FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e AS runtime
RUN apk upgrade --no-cache
RUN apk add --no-cache libstdc++ \
    && addgroup -g 1000 node && adduser -D -u 1000 -G node node
COPY --from=base /usr/local/bin/node /usr/local/bin/node
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
COPY --from=builder --chown=node:node /app/public ./public
COPY --chown=node:node docker/start.cjs ./docker/start.cjs
USER node
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "docker/start.cjs"]
