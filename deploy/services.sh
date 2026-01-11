#!/bin/bash

################################################################################
# PHASE 4: Services
#
# - Installs systemd unit files with automatic process cleanup
# - Stops old systemd services
# - Kills lingering processes aggressively
# - Verifies ports are free
# - Restarts systemd services
# - Restarts nginx
# - Verifies all services are running
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$SCRIPT_DIR"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER PROD_HOME DEPLOY_LOG SERVICES

# Convert SERVICES string to array
read -ra SERVICES <<< "$SERVICES"

if [ ${#SERVICES[@]} -eq 0 ]; then
    log_error "No services configured"
    exit 1
fi

# ===== DRY-RUN MODE =====

if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would ensure Python dependencies are installed"
    log_info "[DRY-RUN] Would install systemd units:"
    for service in "${SERVICES[@]}"; do
        log_info "  - $service"
    done
    log_info "[DRY-RUN] Would stop old systemd services"
    log_info "[DRY-RUN] Would kill lingering processes"
    log_info "[DRY-RUN] Would verify ports are free"
    log_info "[DRY-RUN] Would restart systemd services"
    log_info "[DRY-RUN] Would reload nginx"
    exit 0
fi

# ===== ENSURE PYTHON DEPENDENCIES ARE INSTALLED =====

log_info "Ensuring Python dependencies are installed..."

if ! ssh "$PROD_SERVER" "bash -c 'source \"$VENV_PATH\"/bin/activate && pip install -q -r \"$PROD_HOME\"/backend/requirements-prod.txt'" 2>/dev/null; then
    log_warning "Python dependencies installation had issues (may be OK if already installed)"
fi

# ===== COPY SYSTEMD TEMPLATES TO PRODUCTION =====

log_info "Syncing systemd templates to production..."

if ! rsync -avz --delete "$DEPLOY_DIR/systemd-templates/" "$PROD_SERVER:$PROD_HOME/deploy/systemd-templates/" 2>&1 | tail -5 >> "$DEPLOY_LOG"; then
    log_error "Failed to sync systemd templates"
    exit 1
fi

log_success "Systemd templates synced"

# ===== INSTALL SYSTEMD UNIT FILES =====

log_info "Installing systemd unit files..."

for service in "${SERVICES[@]}"; do
    service_file="${service%.service}.service"
    template_path="$PROD_HOME/deploy/systemd-templates/$service_file"
    target_path="/etc/systemd/system/$service_file"

    log_info "Installing: $target_path"

    if ! ssh "$PROD_SERVER" "test -f '$template_path'" 2>/dev/null; then
        log_warning "Template not found on server: $template_path"
        continue
    fi

    # Copy unit file to systemd directory with sudo
    if ! ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S cp '$template_path' '$target_path' && echo \"$SUDO_PASSWORD\" | sudo -S chmod 644 '$target_path'" 2>/dev/null; then
        log_error "Failed to install: $service_file"
        exit 1
    fi

    log_success "Installed: $service_file"
done

# Reload systemd daemon
log_info "Reloading systemd daemon..."
if ! ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S systemctl daemon-reload" 2>/dev/null; then
    log_error "Failed to reload systemd"
    exit 1
fi
log_success "Systemd daemon reloaded"

# ===== STOP SYSTEMD SERVICES =====

log_section "Stopping systemd services gracefully..."

for service in "${SERVICES[@]}"; do
    log_info "Stopping: $service"
    ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S systemctl stop '$service' 2>/dev/null || true" 2>/dev/null || true
done

sleep 2

# ===== KILL LINGERING PROCESSES =====

log_section "Force killing any lingering processes..."

# Function to free ports
free_port() {
    local port=$1
    local port_name=$2
    local attempts=0
    local max_attempts=3

    log_info "Freeing port $port ($port_name)..."

    while [ $attempts -lt $max_attempts ]; do
        # Check if port is in use
        local pid=$(ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S lsof -i :$port -t 2>/dev/null | head -1" 2>/dev/null || echo "")

        if [ -z "$pid" ]; then
            log_success "Port $port is free"
            return 0
        fi

        log_info "Port $port in use by PID $pid"

        # Try graceful kill first (SIGTERM)
        if [ $attempts -eq 0 ]; then
            log_info "Attempting graceful termination of PID $pid..."
            ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S kill -TERM $pid 2>/dev/null || true" 2>/dev/null || true
            sleep 2
        else
            # Force kill if graceful didn't work
            log_warning "Force killing PID $pid..."
            ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S kill -9 $pid 2>/dev/null || true" 2>/dev/null || true
            sleep 1
        fi

        attempts=$((attempts + 1))
    done

    log_error "Failed to free port $port after $max_attempts attempts"
    return 1
}

log_info "Killing lingering daphne processes..."
ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S pkill -TERM -f daphne 2>/dev/null || true" 2>/dev/null || true

log_info "Killing lingering celery processes..."
ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S pkill -TERM -f 'celery.*worker' 2>/dev/null || true" 2>/dev/null || true
ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S pkill -TERM -f 'celery.*beat' 2>/dev/null || true" 2>/dev/null || true

sleep 2

# Try to free ports if still in use
if ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S lsof -i :8000 -t 2>/dev/null | grep -q ." 2>/dev/null; then
    log_section "Freeing occupied ports..."
    free_port 8000 "Daphne" || exit 1
else
    log_success "Port 8000 is already free"
fi

# ===== VERIFY PORTS ARE FREE =====

log_section "Verifying all ports are free..."

log_info "Checking port 8000..."
if ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S lsof -i :8000 2>/dev/null | grep -q LISTEN" 2>/dev/null; then
    log_error "Port 8000 is still in use!"
    exit 1
fi
log_success "Port 8000 is free"

# Wait for ports to fully release
sleep 2

# ===== RESTART SYSTEMD SERVICES =====

log_section "Starting systemd services..."

failed=false
for service in "${SERVICES[@]}"; do
    log_info "Starting service: $service"

    if ! ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S systemctl start '$service'" 2>/dev/null; then
        log_error "Failed to start: $service"
        failed=true
        continue
    fi

    # Wait for service to stabilize
    sleep 3
    if wait_for_service "$service" 15; then
        log_success "Service ready: $service"
    else
        log_error "Service failed to become ready: $service"
        failed=true
    fi
done

if [ "$failed" = true ]; then
    log_error "Some services failed to start"
    exit 1
fi

# ===== NGINX VERIFICATION & RESTART =====

log_section "Restarting nginx..."

log_info "Verifying nginx configuration..."

# Test nginx config
if ! ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S nginx -t" 2>&1 | grep -q "successful\|test is successful" 2>/dev/null; then
    log_warning "nginx config test output was unclear, attempting reload anyway"
fi

log_info "Reloading nginx..."
if ! ssh "$PROD_SERVER" "echo \"$SUDO_PASSWORD\" | sudo -S systemctl reload nginx" 2>/dev/null; then
    log_error "Failed to reload nginx"
    exit 1
fi

log_success "nginx reloaded successfully"

# ===== VERIFY ALL SERVICES =====

log_section "Verifying all services..."

all_healthy=true
for service in "${SERVICES[@]}" "nginx"; do
    if check_service_status "$service"; then
        log_success "✓ $service is running"
    else
        log_error "✗ $service is NOT running"
        all_healthy=false
    fi
done

if [ "$all_healthy" = false ]; then
    log_error "Some services are not healthy"
    exit 1
fi

log_success "Service phase completed successfully - all services are healthy!"
exit 0
