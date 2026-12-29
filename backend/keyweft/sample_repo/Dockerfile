# syntax=docker/dockerfile:1
ARG NODE_VERSION=20

FROM node:${NODE_VERSION}-alpine AS build
WORKDIR /app
ARG APP_VERSION
ARG NPM_TOKEN
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build && echo "$APP_VERSION" > dist/VERSION

FROM node:${NODE_VERSION}-alpine
WORKDIR /app
ENV NODE_ENV=production \
    PORT=8080
COPY --from=build /app/dist ./dist
COPY --from=build /app/node_modules ./node_modules
EXPOSE ${PORT}
CMD ["node", "dist/server.js"]
