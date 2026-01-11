#!/bin/bash

################################################################################
# PHASE 2: Sync
#
# Synchronizes code from local to production server using rsync
# Also syncs deploy/systemd-templates for service management
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"
LOCAL_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER PROD_HOME DEPLOY_LOG

# ===== SYNC EXECUTION =====

log_info "Starting sync phase..."

if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would sync backend code"
    log_info "[DRY-RUN] Would sync frontend code"
    log_info "[DRY-RUN] Would sync scripts"
    log_info "[DRY-RUN] Would sync deploy/systemd-templates"
    exit 0
fi

# Create necessary directories
log_info "Creating remote directories..."
ssh_cmd "mkdir -p '$PROD_HOME/backend' '$PROD_HOME/frontend' '$PROD_HOME/scripts' '$PROD_HOME/deploy/systemd-templates'" "Create directories" || exit 1

# Define rsync exclusions
RSYNC_OPTS=(-av --delete --delete-delay)
EXCLUSIONS=(
    --exclude='.git'
    --exclude='.gitignore'
    --exclude='.claude'
    --exclude='.pytest_cache'
    --exclude='.coverage'
    --exclude='.env'
    --exclude='.env.*'
    --exclude='.venv'
    --exclude='venv'
    --exclude='*.pyc'
    --exclude='__pycache__'
    --exclude='*.sqlite3'
    --exclude='db.sqlite3'
    --exclude='media/'
    --exclude='staticfiles/'
    --exclude='node_modules/'
    --exclude='.DS_Store'
    --exclude='*.swp'
    --exclude='*.log'
    --exclude='logs/'
    --exclude='dump.rdb'
)

# Sync backend code
log_info "Syncing backend code..."
if ! rsync "${RSYNC_OPTS[@]}" "${EXCLUSIONS[@]}" "$LOCAL_ROOT/backend/" "${PROD_SERVER}:${PROD_HOME}/backend/" >/dev/null 2>&1; then
    log_error "Backend code sync failed"
    exit 1
fi
log_success "Backend code synced"

# Sync scripts (if exists)
if [ -d "$LOCAL_ROOT/scripts" ]; then
    log_info "Syncing scripts..."
    if ! rsync "${RSYNC_OPTS[@]}" --exclude='__pycache__' --exclude='*.pyc' "$LOCAL_ROOT/scripts/" "${PROD_SERVER}:${PROD_HOME}/scripts/" >/dev/null 2>&1; then
        log_error "Scripts sync failed"
        exit 1
    fi
    log_success "Scripts synced"
else
    log_info "[SKIPPED] Scripts directory not found"
fi

# Sync deploy/systemd-templates
log_info "Syncing deploy/systemd-templates..."
if ! rsync -av "$SCRIPT_DIR/systemd-templates/" "${PROD_SERVER}:${PROD_HOME}/deploy/systemd-templates/" >/dev/null 2>&1; then
    log_error "Systemd templates sync failed"
    exit 1
fi
log_success "Systemd templates synced"

# Sync frontend dist (if not skipped)
if [ "${SKIP_FRONTEND:-false}" = false ] && [ -d "$LOCAL_ROOT/frontend/dist" ]; then
    log_info "Syncing frontend dist..."
    if ! rsync -av "$LOCAL_ROOT/frontend/dist/" "${PROD_SERVER}:${PROD_HOME}/frontend/dist/" >/dev/null 2>&1; then
        log_error "Frontend dist sync failed"
        exit 1
    fi
    log_success "Frontend dist synced"
fi

# Sync frontend (if not skipped)
if [ "${SKIP_FRONTEND:-false}" = false ]; then
    log_info "Syncing frontend code..."
    if ! rsync "${RSYNC_OPTS[@]}" --exclude='dist' "$LOCAL_ROOT/frontend/" "${PROD_SERVER}:${PROD_HOME}/frontend/" >/dev/null 2>&1; then
        log_error "Frontend code sync failed"
        exit 1
    fi
    log_success "Frontend code synced"
else
    log_info "[SKIPPED] Frontend sync"
fi

log_success "Sync phase completed"
exit 0
