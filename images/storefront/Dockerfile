# Stage 1: Dependencies
FROM node:18-alpine AS deps
WORKDIR /app
COPY package*.json ./
RUN npm install

# Stage 2: Build
FROM node:18-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_PUBLIC_MEDUSA_BACKEND_URL=http://__BACKEND_URL__
ENV MEDUSA_BACKEND_URL=http://__BACKEND_URL__
ENV NEXT_PUBLIC_MEDUSA_PUBLISHABLE_KEY=pk_dummy
RUN npm run build

# Stage 3: Runtime
FROM node:18-alpine AS runtime
WORKDIR /app
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/package*.json ./
COPY --from=builder /app/next.config.js ./
COPY --from=builder /app/check-env-variables.js ./
COPY --from=deps /app/node_modules ./node_modules
COPY fetch-pk.js ./
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["npm", "start"]
