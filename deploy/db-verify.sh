#!/bin/bash

################################################################################
# PHASE 5.6: Database Verification
#
# Comprehensive database health check and validation:
# - PostgreSQL connectivity (SELECT 1 test)
# - Django migrations table integrity
# - Pending migrations detection
# - Database user permissions (CONNECT, USAGE)
# - Database encoding validation (UTF-8)
# - Last 5 migrations applied listing
# - Backup directory timestamp verification
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# ===== CONFIGURATION =====

readonly DB_VERIFY_TIMEOUT=30
readonly MIGRATIONS_LIMIT=5

# Load configuration
if [ -f "$SCRIPT_DIR/.env" ]; then
    set +u
    source "$SCRIPT_DIR/.env"
    set -u
fi

# Validate required variables
validate_required_vars PROD_SERVER PROD_HOME VENV_PATH DB_NAME DB_USER

# Optional variables with defaults
BACKUP_DIR="${BACKUP_DIR:-/home/mg/backups}"
VERBOSE="${VERBOSE:-false}"
DRY_RUN="${DRY_RUN:-false}"

# ===== FUNCTIONS =====

test_postgresql_connectivity() {
    log_info "Testing PostgreSQL connectivity with SELECT 1..."

    local cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c 'SELECT 1;' 2>&1"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would test PostgreSQL on ${PROD_SERVER}"
        return 0
    fi

    local result
    if result=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        if echo "$result" | grep -q "1 row"; then
            log_success "PostgreSQL connectivity OK"
            return 0
        else
            log_error "PostgreSQL SELECT 1 test failed"
            return 1
        fi
    else
        log_error "PostgreSQL connectivity test failed: $result"
        return 1
    fi
}

verify_django_migrations_table() {
    log_info "Verifying django_migrations table exists and has entries..."

    local cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c \"\
        SELECT COUNT(*) FROM information_schema.tables \
        WHERE table_schema = 'public' AND table_name = 'django_migrations';\" 2>&1"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would verify django_migrations table"
        return 0
    fi

    local result
    if result=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        if echo "$result" | grep -q "1"; then
            log_success "django_migrations table exists"

            # Check for recent entries
            local entries_cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c \"\
                SELECT COUNT(*) FROM django_migrations;\" 2>&1"

            if result=$(ssh "$PROD_SERVER" "$entries_cmd" 2>&1); then
                if echo "$result" | grep -qE "[0-9]+"; then
                    local count=$(echo "$result" | grep -oE "[0-9]+" | head -1)
                    log_success "django_migrations table has $count entries"
                    return 0
                fi
            fi
        else
            log_error "django_migrations table not found"
            return 1
        fi
    else
        log_error "Failed to verify django_migrations table: $result"
        return 1
    fi
}

check_pending_migrations() {
    log_info "Checking for pending migrations..."

    local cmd="cd '$PROD_HOME' && source '$VENV_PATH/bin/activate' && \
        timeout $DB_VERIFY_TIMEOUT python manage.py showmigrations --plan 2>&1 | grep -c '\[ \]' || echo 0"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would check pending migrations"
        return 0
    fi

    local pending
    if pending=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        if [ "$pending" -eq 0 ]; then
            log_success "No pending migrations"
            return 0
        else
            log_warning "Found $pending pending migrations (may be intentional)"
            return 0
        fi
    else
        log_warning "Could not check pending migrations: $pending"
        return 0
    fi
}

validate_db_user_permissions() {
    log_info "Validating database user permissions..."

    local cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c \"\
        SELECT grantee, privilege_type \
        FROM information_schema.table_privileges \
        WHERE table_name = 'django_migrations' AND privilege_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE');\" 2>&1"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would validate user permissions"
        return 0
    fi

    local result
    if result=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        if echo "$result" | grep -q "$DB_USER"; then
            log_success "User $DB_USER has appropriate database permissions"
            return 0
        else
            log_warning "Could not fully verify user permissions (may be superuser)"
            return 0
        fi
    else
        log_warning "Could not check user permissions: $result"
        return 0
    fi
}

check_database_encoding() {
    log_info "Checking database encoding (should be UTF-8)..."

    local cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c \"\
        SELECT encoding FROM pg_database WHERE datname = '$DB_NAME';\" 2>&1"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would check database encoding"
        return 0
    fi

    local result
    if result=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        if echo "$result" | grep -qE "UTF8|UNICODE"; then
            log_success "Database encoding is UTF-8 compatible"
            return 0
        else
            log_error "Database encoding is not UTF-8: $result"
            return 1
        fi
    else
        log_error "Failed to check database encoding: $result"
        return 1
    fi
}

list_last_migrations() {
    log_info "Listing last $MIGRATIONS_LIMIT migrations applied..."

    local cmd="timeout $DB_VERIFY_TIMEOUT psql -U '$DB_USER' -d '$DB_NAME' -h localhost -c \"\
        SELECT app, name, applied FROM django_migrations \
        ORDER BY applied DESC LIMIT $MIGRATIONS_LIMIT;\" 2>&1"

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would list last migrations"
        return 0
    fi

    local result
    if result=$(ssh "$PROD_SERVER" "$cmd" 2>&1); then
        log_info "Recent migrations:"
        echo "$result" | while read -r line; do
            [ -n "$line" ] && echo "  $line"
        done
        log_success "Migration listing completed"
        return 0
    else
        log_error "Failed to list migrations: $result"
        return 1
    fi
}

verify_backup_completion() {
    log_info "Verifying backup directory exists and has recent files..."

    if [ "$DRY_RUN" = true ]; then
        log_info "[DRY-RUN] Would verify backup directory"
        return 0
    fi

    # Check if backup directory exists
    local dir_check="[ -d '$BACKUP_DIR' ] && echo 'exists' || echo 'not_found'"

    if ! ssh "$PROD_SERVER" "$dir_check" 2>&1 | grep -q "exists"; then
        log_warning "Backup directory does not exist: $BACKUP_DIR"
        return 0
    fi

    log_success "Backup directory exists: $BACKUP_DIR"

    # Check for recent backups (modified within last 7 days)
    local recent_check="find '$BACKUP_DIR' -type f -mtime -7 2>/dev/null | wc -l"

    local recent_count
    if recent_count=$(ssh "$PROD_SERVER" "$recent_check" 2>&1); then
        if [ "$recent_count" -gt 0 ]; then
            log_success "Found $recent_count backup files modified in last 7 days"
            return 0
        else
            log_warning "No recent backup files found (last modified > 7 days ago)"
            return 0
        fi
    else
        log_warning "Could not check backup modification time"
        return 0
    fi
}

# ===== MAIN EXECUTION =====

log_section "Database Verification (Phase 5.6)"

# Check SSH connection first
if ! check_ssh_connection; then
    log_error "Cannot proceed without SSH connection"
    exit 1
fi

failures=0

# Execute verification steps
if ! test_postgresql_connectivity; then
    ((failures++))
fi

if ! verify_django_migrations_table; then
    ((failures++))
fi

check_pending_migrations

validate_db_user_permissions

if ! check_database_encoding; then
    ((failures++))
fi

list_last_migrations

verify_backup_completion

# ===== SUMMARY =====

log_section "Database Verification Summary"

if [ $failures -eq 0 ]; then
    log_success "All critical database checks passed"
    exit 0
else
    log_error "Database verification failed with $failures critical error(s)"
    exit 1
fi
