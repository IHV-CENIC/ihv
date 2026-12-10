#!/bin/sh
set -e

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🚀 Starting ThingsBoard DinD Deployment"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Wait for Docker daemon to be ready
echo "⏳ Waiting for Docker daemon..."
timeout=60
while [ $timeout -gt 0 ]; do
  if docker info >/dev/null 2>&1; then
    echo "✅ Docker daemon is ready"
    break
  fi
  sleep 2
  timeout=$((timeout - 2))
done

if [ $timeout -le 0 ]; then
  echo "❌ Docker daemon failed to start"
  exit 1
fi

cd /workspace

# Check if this is first time setup (no postgres data)
if [ ! -f /data/postgres/.initialized ]; then
  echo "📦 First time setup - initializing database..."
  docker-compose run --rm -e INSTALL_TB=true -e LOAD_DEMO=true thingsboard-ce
  touch /data/postgres/.initialized
  echo "✅ Database initialized"
else
  echo "✅ Database already initialized, skipping setup"
fi

# Start all services
echo "🚀 Starting all services..."
docker-compose up -d

echo "✅ All services started!"
echo ""
echo "Services running:"
docker-compose ps
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🎉 ThingsBoard is ready!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Keep container running and tail logs
exec docker-compose logs -f thingsboard-ce
