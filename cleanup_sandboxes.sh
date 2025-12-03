#!/bin/bash

# Script to stop and remove all running sandbox containers

echo "🧹 Cleaning up sandbox containers..."

# Find all containers with label 'sandbox=true'
SANDBOX_CONTAINERS=$(docker ps -a --filter "label=sandbox=true" --format "{{.ID}}" | tr '\n' ' ')

if [ -z "$SANDBOX_CONTAINERS" ]; then
    echo "✅ No sandbox containers found"
    exit 0
fi

echo "Found sandbox containers:"
docker ps -a --filter "label=sandbox=true" --format "table {{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}"

echo ""
echo "Stopping and removing containers..."

# Stop and remove each container
for container in $SANDBOX_CONTAINERS; do
    echo "  → Stopping $container..."
    docker stop "$container" 2>/dev/null
    echo "  → Removing $container..."
    docker rm "$container" 2>/dev/null
done

echo ""
echo "✅ Cleanup complete!"

# Show remaining containers (if any)
REMAINING=$(docker ps -a --filter "label=sandbox=true" --format "{{.ID}}")
if [ -z "$REMAINING" ]; then
    echo "✅ All sandbox containers removed"
else
    echo "⚠️  Some containers still remain:"
    docker ps -a --filter "label=sandbox=true" --format "table {{.ID}}\t{{.Names}}\t{{.Status}}"
fi

