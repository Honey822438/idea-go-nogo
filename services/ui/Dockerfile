FROM node:22.12-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY services/ui/index.html services/ui/vite.config.js ./
COPY services/ui/src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
# apply published security fixes on top of the pinned base image
USER root
RUN apk upgrade --no-cache
USER 101
ENV API_BASE=/api GATEWAY_URL=http://gateway:8000
COPY services/ui/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8000
