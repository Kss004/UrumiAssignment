#!/bin/sh
set -e

echo "=== MedusaJS Backend Startup ==="

echo "Running database migrations..."
npx medusa db:migrate

echo "Syncing links..."
npx medusa db:sync-links

echo "Seeding demo data..."
npx medusa exec ./src/scripts/seed.ts || echo "Seed completed or already seeded"

echo "Creating admin user..."
npx medusa user -e admin@medusa-test.com -p supersecret123 || echo "Admin user already exists"

echo "=== Starting MedusaJS server ==="
exec "$@"
