#!/bin/sh
set -e

echo "=== MedusaJS Storefront Startup ==="

# Fetch publishable API key from backend
# fetch-pk.js writes the token to stdout, logs to stderr
echo "Fetching publishable API key from backend..."
PK=$(node /app/fetch-pk.js) || true

if [ -n "$PK" ]; then
  echo "Got publishable API key: $(echo $PK | cut -c1-12)..."

  # Export as env var so next.config.js check-env-variables passes
  export NEXT_PUBLIC_MEDUSA_PUBLISHABLE_KEY="$PK"

  # Replace placeholder in .next build files
  find .next -type f \( -name "*.js" -o -name "*.json" -o -name "*.html" \) \
    -exec sed -i "s/pk_dummy/$PK/g" {} + 2>/dev/null || true
else
  echo "WARNING: Could not fetch publishable API key. Storefront may not work correctly."
fi

# Replace backend URL placeholder
if [ -n "$NEXT_PUBLIC_MEDUSA_BACKEND_URL" ]; then
  echo "Injecting backend URL: $NEXT_PUBLIC_MEDUSA_BACKEND_URL"

  find .next -type f -name "*.js" -exec sed -i "s|http://__BACKEND_URL__|$NEXT_PUBLIC_MEDUSA_BACKEND_URL|g" {} + 2>/dev/null || true
  find .next -type f -name "*.json" -exec sed -i "s|http://__BACKEND_URL__|$NEXT_PUBLIC_MEDUSA_BACKEND_URL|g" {} + 2>/dev/null || true
  find .next -type f -name "*.html" -exec sed -i "s|http://__BACKEND_URL__|$NEXT_PUBLIC_MEDUSA_BACKEND_URL|g" {} + 2>/dev/null || true
fi

echo "=== Starting Next.js server ==="
exec "$@"
