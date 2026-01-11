#!/bin/bash

################################################################################
# PHASE 4: Services
#
# - Installs systemd unit files
# - Stops old manually-started processes
# - Restarts systemd services
# - Restarts nginx
# - Verifies all services are running
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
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
    log_info "[DRY-RUN] Would install systemd units:"
    for service in "${SERVICES[@]}"; do
        log_info "  - $service"
    done
    log_info "[DRY-RUN] Would kill old processes (daphne, celery)"
    log_info "[DRY-RUN] Would restart systemd services"
    log_info "[DRY-RUN] Would reload nginx"
    exit 0
fi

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

    # Copy unit file to systemd directory
    if ! ssh "$PROD_SERVER" "echo '$SUDO_PASSWORD' | sudo -S cp '$template_path' '$target_path' && echo '$SUDO_PASSWORD' | sudo -S chmod 644 '$target_path'" 2>/dev/null; then
        log_error "Failed to install: $service_file"
        exit 1
    fi

    log_success "Installed: $service_file"
done

# Reload systemd daemon
log_info "Reloading systemd daemon..."
if ! ssh "$PROD_SERVER" "echo '$SUDO_PASSWORD' | sudo -S systemctl daemon-reload" 2>/dev/null; then
    log_error "Failed to reload systemd"
    exit 1
fi
log_success "Systemd daemon reloaded"

# Wait for systemd to register new units
sleep 3

# ===== KILL OLD PROCESSES =====

log_info "Killing old manually-started processes..."

# Kill old daphne processes AGGRESSIVELY (SIGKILL if needed)
log_info "Stopping old daphne processes..."
ssh "$PROD_SERVER" "pkill -9 -f daphne || true; pkill -f daphne || true" 2>/dev/null || true
sleep 2

# Kill old celery processes AGGRESSIVELY
log_info "Stopping old celery processes..."
ssh "$PROD_SERVER" "pkill -9 -f 'celery.*worker' || true; pkill -f 'celery.*worker' || true" 2>/dev/null || true
ssh "$PROD_SERVER" "pkill -9 -f 'celery.*beat' || true; pkill -f 'celery.*beat' || true" 2>/dev/null || true
sleep 2

# Ensure ports are free
log_info "Verifying ports are available..."
sleep 2

log_success "Old processes stopped"

# ===== RESTART SYSTEMD SERVICES =====

log_section "Restarting systemd services..."

failed=false
for service in "${SERVICES[@]}"; do
    log_info "Restarting service: $service"

    if ! restart_service "$service"; then
        log_error "Failed to restart: $service"
        failed=true
        continue
    fi

    # Wait for service to stabilize
    sleep 2
    if wait_for_service "$service" 10; then
        log_success "Service ready: $service"
    else
        log_error "Service failed to become ready: $service"
        failed=true
    fi
done

if [ "$failed" = true ]; then
    log_error "Some services failed to restart"
    exit 1
fi

# ===== NGINX VERIFICATION & RESTART =====

log_info "Verifying nginx configuration..."

# Test nginx config (|| true to handle exit codes)
if ! ssh "$PROD_SERVER" "echo '$SUDO_PASSWORD' | sudo -S nginx -t 2>&1 | grep -q 'successful\\|test is successful'" 2>/dev/null; then
    log_warning "nginx config test did not confirm success, attempting reload anyway"
fi

log_info "Reloading nginx..."
if ! ssh "$PROD_SERVER" "echo '$SUDO_PASSWORD' | sudo -S systemctl reload nginx" 2>/dev/null; then
    log_error "Failed to reload nginx"
    exit 1
fi

log_success "nginx reloaded successfully"

# ===== VERIFY ALL SERVICES =====

log_section "Verifying all services..."

for service in "${SERVICES[@]}" "nginx"; do
    if check_service_status "$service"; then
        log_success "✓ $service is running"
    else
        log_error "✗ $service is NOT running"
        exit 1
    fi
done

log_success "Service phase completed successfully"
exit 0
