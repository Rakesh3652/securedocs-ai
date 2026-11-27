# frontend/Dockerfile: build the React app, then serve it with nginx.

# ---------- Stage 1: build ----------
FROM node:22-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci                                  # install the EXACT versions from package-lock.json

COPY . .
ARG VITE_API_URL=/api                       # a build setting, default "/api"
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build                           # creates optimized static files in /app/dist

# ---------- Stage 2: serve ----------
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html