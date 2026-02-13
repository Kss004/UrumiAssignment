# Stage 1: Build
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

# Stage 2: Runtime (production dependencies only)
FROM node:20-alpine AS runtime
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY --from=builder /app/.medusa ./.medusa
COPY --from=builder /app/src ./src
COPY medusa-config.ts ./
COPY tsconfig.json ./
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

EXPOSE 9000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["npm", "start"]
