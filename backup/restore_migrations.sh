#!/bin/bash

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="$SCRIPT_DIR"

echo "========================================"
echo "THE_BOT Migration Restoration Script"
echo "========================================"
echo ""

if [ ! -d "$BACKUP_DIR/migrations" ]; then
  echo "ERROR: backup/migrations directory not found!"
  exit 1
fi

if [ ! -d "$BACKUP_DIR/models" ]; then
  echo "ERROR: backup/models directory not found!"
  exit 1
fi

APPS=("accounts" "payments" "materials" "assignments" "chat" "reports" "notifications" "applications" "core" "scheduling" "knowledge_graph" "invoices")

echo "Restoring migrations and models..."
echo ""

RESTORED_COUNT=0

for app in "${APPS[@]}"; do
  if [ -d "$BACKUP_DIR/migrations/$app" ]; then
    echo "Restoring $app migrations..."
    mkdir -p "$PROJECT_ROOT/backend/$app/migrations"

    # Copy migration files
    for file in "$BACKUP_DIR/migrations/$app"/*.py; do
      if [ -f "$file" ]; then
        filename=$(basename "$file")
        cp -v "$file" "$PROJECT_ROOT/backend/$app/migrations/$filename"
        ((RESTORED_COUNT++))
      fi
    done
  fi

  if [ -f "$BACKUP_DIR/models/${app}.py" ]; then
    echo "Restoring $app models..."
    cp -v "$BACKUP_DIR/models/${app}.py" "$PROJECT_ROOT/backend/$app/models.py"
    ((RESTORED_COUNT++))
  fi
done

echo ""
echo "========================================"
echo "Restoration Complete"
echo "========================================"
echo "Files restored: $RESTORED_COUNT"
echo ""
echo "Next steps:"
echo "1. Verify migrations: cd $PROJECT_ROOT/backend && python manage.py showmigrations"
echo "2. Check for conflicts: git status"
echo "3. If conflicts exist, review them manually"
echo "4. Apply migrations: python manage.py migrate"
echo ""
