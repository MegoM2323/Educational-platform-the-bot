#!/bin/bash

################################################################################
# PHASE 5.9: Version Record
#
# Records deployment metadata and version information:
# - Git commit hash and branch
# - Deployment timestamp and duration
# - Deploying user information
# - Python and Django versions
# - Write to remote server version file
#
# Non-critical phase - warnings on failure, not fatal
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
if ! validate_required_vars PROD_SERVER PROD_HOME DEPLOY_LOG; then
    log_warning "Missing required variables for version recording"
    exit 0
fi

# Optional variables with defaults
VENV_PATH="${VENV_PATH:-$PROD_HOME/venv}"
DEPLOY_START_TIME="${DEPLOY_START_TIME:-}"

log_section "Phase 5.9: Recording Deployment Version Metadata"

# ===== GET GIT INFORMATION =====

log_info "Collecting git information..."

GIT_COMMIT=""
GIT_BRANCH=""

if git rev-parse HEAD > /dev/null 2>&1; then
    GIT_COMMIT=$(git rev-parse HEAD 2>/dev/null || echo "unknown")
    GIT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
    log_success "Git commit: $GIT_COMMIT"
    log_success "Git branch: $GIT_BRANCH"
else
    log_warning "Could not retrieve git information"
    GIT_COMMIT="unknown"
    GIT_BRANCH="unknown"
fi

# ===== GET DEPLOYMENT TIMESTAMP =====

log_info "Recording deployment timestamp..."

DEPLOYMENT_TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
log_success "Timestamp: $DEPLOYMENT_TIMESTAMP"

# ===== GET DEPLOYING USER =====

DEPLOYED_BY=$(whoami)
log_success "Deployed by: $DEPLOYED_BY"

# ===== CALCULATE DEPLOYMENT DURATION =====

DEPLOYMENT_DURATION=0

if [ -f "$DEPLOY_LOG" ] && [ -n "$DEPLOY_START_TIME" ]; then
    log_info "Calculating deployment duration..."

    # Parse timestamps from DEPLOY_LOG
    local start_ts=$(grep -m1 "Timestamp: " "$DEPLOY_LOG" | sed 's/.*Timestamp: //' | tr -d '\033[[0-9;m' | head -c 15)

    if [ -n "$start_ts" ]; then
        # Convert YYYYMMdd_HHmmss to seconds
        if [[ "$start_ts" =~ ([0-9]{8})_([0-9]{6}) ]]; then
            local date_part="${BASH_REMATCH[1]}"
            local time_part="${BASH_REMATCH[2]}"

            # Parse date and time components
            local year=${date_part:0:4}
            local month=${date_part:4:2}
            local day=${date_part:6:2}
            local hour=${time_part:0:2}
            local min=${time_part:2:2}
            local sec=${time_part:4:2}

            # Convert to epoch seconds using date command
            local start_epoch=$(date -d "$year-$month-$day $hour:$min:$sec" +%s 2>/dev/null || echo 0)
            local current_epoch=$(date +%s)

            if [ "$start_epoch" -gt 0 ]; then
                DEPLOYMENT_DURATION=$((current_epoch - start_epoch))
                log_success "Duration: ${DEPLOYMENT_DURATION}s"
            fi
        fi
    fi
fi

# ===== GET PYTHON & DJANGO VERSIONS =====

PYTHON_VERSION="unknown"
DJANGO_VERSION="unknown"

if [ "${DRY_RUN:-false}" != "true" ]; then
    log_info "Retrieving Python and Django versions from remote..."

    # Get Python version
    if PYTHON_VERSION=$(ssh_cmd "source '$VENV_PATH/bin/activate' && python --version 2>&1 | awk '{print \$2}'" "Get Python version" 2>/dev/null); then
        [ -z "$PYTHON_VERSION" ] && PYTHON_VERSION="unknown"
        log_success "Python: $PYTHON_VERSION"
    else
        log_warning "Could not retrieve Python version"
    fi

    # Get Django version
    if DJANGO_VERSION=$(ssh_cmd "source '$VENV_PATH/bin/activate' && python -c 'import django; print(django.get_version())' 2>/dev/null" "Get Django version" 2>/dev/null); then
        [ -z "$DJANGO_VERSION" ] && DJANGO_VERSION="unknown"
        log_success "Django: $DJANGO_VERSION"
    else
        log_warning "Could not retrieve Django version"
    fi
else
    log_info "[DRY-RUN] Would retrieve Python and Django versions from remote"
    PYTHON_VERSION="[DRY-RUN]"
    DJANGO_VERSION="[DRY-RUN]"
fi

# ===== GET SYSTEM INFO =====

HOST_OS="Linux"
if [ "${DRY_RUN:-false}" != "true" ]; then
    if HOST_OS=$(ssh_cmd "uname -s" "Get OS" 2>/dev/null); then
        [ -z "$HOST_OS" ] && HOST_OS="unknown"
    else
        HOST_OS="unknown"
    fi
fi

# ===== BUILD VERSION FILE CONTENT =====

VERSION_FILE="/home/mg/.deployment-version"
VERSION_CONTENT=$(cat <<EOF
DEPLOYMENT_TIMESTAMP=$DEPLOYMENT_TIMESTAMP
GIT_COMMIT=$GIT_COMMIT
GIT_BRANCH=$GIT_BRANCH
DEPLOYED_BY=$DEPLOYED_BY
DEPLOYMENT_DURATION=$DEPLOYMENT_DURATION
PYTHON_VERSION=$PYTHON_VERSION
DJANGO_VERSION=$DJANGO_VERSION
DEPLOYMENT_LOG=$DEPLOY_LOG
HOST_OS=$HOST_OS
EOF
)

# ===== WRITE VERSION FILE TO REMOTE =====

log_info "Writing version metadata to $VERSION_FILE..."

if [ "${DRY_RUN:-false}" = "true" ]; then
    log_info "[DRY-RUN] Would write to $VERSION_FILE:"
    echo "$VERSION_CONTENT" | while IFS= read -r line; do
        log_info "  $line"
    done
else
    # Create remote file via SSH
    if ssh_cmd "cat > '$VERSION_FILE' << 'VERSIONEOF'
$VERSION_CONTENT
VERSIONEOF
chmod 644 '$VERSION_FILE'" "Write version file" 2>/dev/null; then
        log_success "Version metadata written to $VERSION_FILE"
    else
        log_warning "Could not write version file to remote (non-critical)"
    fi
fi

# ===== LOG SUMMARY =====

log_section "Deployment Version Record Summary"
log_info "Timestamp: $DEPLOYMENT_TIMESTAMP"
log_info "Git Commit: $GIT_COMMIT"
log_info "Git Branch: $GIT_BRANCH"
log_info "Deployed By: $DEPLOYED_BY"
log_info "Duration: ${DEPLOYMENT_DURATION}s"
log_info "Python: $PYTHON_VERSION"
log_info "Django: $DJANGO_VERSION"
log_info "OS: $HOST_OS"
log_success "Version record phase completed"

# Append summary to deploy log
{
    echo ""
    echo "=== DEPLOYMENT VERSION RECORD ==="
    echo "Timestamp: $DEPLOYMENT_TIMESTAMP"
    echo "Git Commit: $GIT_COMMIT"
    echo "Git Branch: $GIT_BRANCH"
    echo "Deployed By: $DEPLOYED_BY"
    echo "Duration: ${DEPLOYMENT_DURATION}s"
    echo "Python: $PYTHON_VERSION"
    echo "Django: $DJANGO_VERSION"
    echo "OS: $HOST_OS"
    echo "Version File: $VERSION_FILE"
} | tee -a "$DEPLOY_LOG"

exit 0
