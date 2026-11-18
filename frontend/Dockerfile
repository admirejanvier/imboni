# Imboni frontend image (Next.js). Not built on the development machine (no Docker);
# build and test it in CI or on a Docker host first.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG NEXT_PUBLIC_CSRF_COOKIE=__Host-imboni_csrf
ENV NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_CSRF_COOKIE=$NEXT_PUBLIC_CSRF_COOKIE
RUN npm run build

FROM node:24-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
RUN addgroup -S imboni && adduser -S imboni -G imboni
COPY --from=build --chown=imboni:imboni /app/.next ./.next
COPY --from=build --chown=imboni:imboni /app/public ./public
COPY --from=build --chown=imboni:imboni /app/node_modules ./node_modules
COPY --from=build --chown=imboni:imboni /app/package.json ./package.json
COPY --from=build --chown=imboni:imboni /app/next.config.ts ./next.config.ts
USER imboni
EXPOSE 3000
CMD ["npx", "next", "start", "-p", "3000"]
