# proxyforge frontend image
#
# Two-stage: build the React bundle with Node, then serve the static dist
# folder with nginx (which also reverse-proxies /api → backend:8000).

# ------------- stage 1: build -----------------------------------------------
FROM node:22-slim AS build

WORKDIR /app

COPY package.json /app/package.json
# Generate the lockfile during the build if one isn't checked in yet, so the
# image works on a freshly cloned repo. Replace with `npm ci` once you have
# a committed package-lock.json.
RUN npm install --no-audit --no-fund

COPY index.html /app/index.html
COPY vite.config.js /app/vite.config.js
COPY src /app/src

RUN npm run build

# ------------- stage 2: serve ----------------------------------------------
FROM nginx:1.27-alpine

# Run nginx as a non-root user. The official image does this for us already
# in nginxinc/nginx-unprivileged, but on the regular image we need to fix
# permissions ourselves.
RUN addgroup -g 1001 -S proxyforge \
 && adduser -u 1001 -S proxyforge -G proxyforge \
 && touch /var/run/nginx.pid \
 && chown -R proxyforge:proxyforge /var/cache/nginx /var/run/nginx.pid /etc/nginx/conf.d

COPY --chown=proxyforge:proxyforge nginx.conf /etc/nginx/nginx.conf
COPY --chown=proxyforge:proxyforge --from=build /app/dist /usr/share/nginx/html

USER proxyforge

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget --quiet --tries=1 --spider http://127.0.0.1:8080/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
