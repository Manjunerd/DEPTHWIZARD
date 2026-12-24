# Multi-stage build: compile the Vite app, then serve the static output. For local development, prefer
# `npm run dev` (hot reload) -- this Dockerfile is for a deployment-style build/preview, per the spec's
# request for a Docker path alongside the plain npm workflow.
FROM node:20-slim AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM node:20-slim
WORKDIR /app
RUN npm install -g serve
COPY --from=build /app/dist ./dist
EXPOSE 5173
CMD ["serve", "-s", "dist", "-l", "5173"]
