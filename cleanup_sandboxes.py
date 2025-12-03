#!/usr/bin/env python3
"""
Script to stop and remove all running sandbox containers.
Usage: python cleanup_sandboxes.py [--dry-run]
"""

import subprocess
import sys
import json
from typing import List, Dict

def get_sandbox_containers() -> List[Dict[str, str]]:
    """Get all containers with label 'sandbox=true'."""
    try:
        result = subprocess.run(
            ["docker", "ps", "-a", "--filter", "label=sandbox=true", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            check=True
        )
        
        containers = []
        for line in result.stdout.strip().split('\n'):
            if line:
                container = json.loads(line)
                containers.append({
                    'id': container['ID'],
                    'name': container['Names'],
                    'status': container['Status'],
                    'image': container['Image']
                })
        
        return containers
    except subprocess.CalledProcessError as e:
        print(f"❌ Error getting containers: {e}", file=sys.stderr)
        return []

def stop_and_remove_container(container_id: str, container_name: str, dry_run: bool = False) -> bool:
    """Stop and remove a container."""
    try:
        if dry_run:
            print(f"  [DRY-RUN] Would stop and remove: {container_name} ({container_id})")
            return True
        
        # Stop container
        print(f"  → Stopping {container_name}...", end=" ")
        subprocess.run(
            ["docker", "stop", container_id],
            capture_output=True,
            timeout=30,
            check=False  # Don't fail if already stopped
        )
        print("✓")
        
        # Remove container
        print(f"  → Removing {container_name}...", end=" ")
        subprocess.run(
            ["docker", "rm", container_id],
            capture_output=True,
            timeout=10,
            check=True
        )
        print("✓")
        
        return True
    except subprocess.TimeoutExpired:
        print(f"⏱️  Timeout - force removing")
        subprocess.run(["docker", "rm", "-f", container_id], capture_output=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed: {e}", file=sys.stderr)
        return False

def main():
    dry_run = "--dry-run" in sys.argv
    
    if dry_run:
        print("🔍 DRY-RUN MODE: No containers will be modified\n")
    
    print("🧹 Cleaning up sandbox containers...\n")
    
    # Get all sandbox containers
    containers = get_sandbox_containers()
    
    if not containers:
        print("✅ No sandbox containers found")
        return 0
    
    # Display found containers
    print(f"Found {len(containers)} sandbox container(s):")
    for c in containers:
        status_icon = "🟢" if "Up" in c['status'] else "🔴"
        print(f"  {status_icon} {c['name'][:20]:20} ({c['id'][:12]}) - {c['status']}")
    
    print()
    
    # Ask for confirmation if not dry-run
    if not dry_run:
        response = input("⚠️  Proceed with cleanup? [y/N]: ").strip().lower()
        if response not in ['y', 'yes']:
            print("❌ Cleanup cancelled")
            return 1
        print()
    
    # Stop and remove each container
    success_count = 0
    for container in containers:
        if stop_and_remove_container(container['id'], container['name'], dry_run):
            success_count += 1
    
    print()
    print(f"✅ Cleanup complete! ({success_count}/{len(containers)} successful)")
    
    # Verify cleanup
    if not dry_run:
        remaining = get_sandbox_containers()
        if remaining:
            print(f"\n⚠️  {len(remaining)} container(s) still remain:")
            for c in remaining:
                print(f"  - {c['name']} ({c['id'][:12]})")
            return 1
        else:
            print("✅ All sandbox containers removed")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())

