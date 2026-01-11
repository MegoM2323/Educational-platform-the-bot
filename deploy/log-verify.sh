#!/bin/bash

################################################################################
# PHASE 5.7: Systemd Log Verification
#
# Analyzes systemd logs for error patterns, tracebacks, and service issues
# to ensure all services are running cleanly without critical errors.
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER DEPLOY_LOG SERVICES

# Convert SERVICES string to array
read -ra SERVICES_ARRAY <<< "$SERVICES"

if [ ${#SERVICES_ARRAY[@]} -eq 0 ]; then
    log_error "No services configured"
    exit 1
fi

# ===== CONSTANTS =====
readonly CRITICAL_PATTERNS=("ERROR" "CRITICAL" "Traceback" "Exception")
readonly WARNING_PATTERNS=("WARNING" "Failed" "failed")
readonly IGNORE_PATTERNS=("DEBUG" "INFO")
readonly LOG_LINES=100
readonly TIME_WINDOW="5m"

# ===== STATE VARIABLES =====
total_errors=0
total_warnings=0
restart_loop_detected=false
critical_found=false

# ===== HELPER FUNCTIONS =====

analyze_service_logs() {
    local service="$1"
    local service_errors=0
    local service_warnings=0
    local service_tracebacks=0
    local restart_count=0

    log_info "Analyzing logs for service: $service"

    if [ "${DRY_RUN:-false}" = true ]; then
        log_info "[DRY-RUN] Would analyze logs for $service"
        return 0
    fi

    # Fetch raw logs
    local raw_logs
    raw_logs=$(ssh "$PROD_SERVER" "journalctl -u '$service' -n $LOG_LINES --no-pager 2>/dev/null" || echo "")

    if [ -z "$raw_logs" ]; then
        log_warning "Could not retrieve logs for $service (service may not exist)"
        return 0
    fi

    # Count ERROR/CRITICAL messages
    service_errors=$(echo "$raw_logs" | grep -cE "(ERROR|CRITICAL)" || true)

    # Count WARNING messages
    service_warnings=$(echo "$raw_logs" | grep -cE "WARNING" || true)

    # Count Python tracebacks and exceptions
    service_tracebacks=$(echo "$raw_logs" | grep -cE "(Traceback|Exception|raise)" || true)

    # Check for restart loops (multiple Started/Restarted in 5 minutes)
    restart_count=$(echo "$raw_logs" | grep -cE "(Started|Restarted)" || true)

    # Display service summary
    log_info "Service: $service"
    if [ $service_errors -gt 0 ]; then
        log_error "  ERROR/CRITICAL messages: $service_errors"
        total_errors=$((total_errors + service_errors))
        critical_found=true
    else
        log_success "  ERROR/CRITICAL messages: 0"
    fi

    if [ $service_warnings -gt 0 ]; then
        log_warning "  WARNING messages: $service_warnings"
        total_warnings=$((total_warnings + service_warnings))
    else
        log_success "  WARNING messages: 0"
    fi

    if [ $service_tracebacks -gt 0 ]; then
        log_error "  Python Tracebacks/Exceptions: $service_tracebacks"
        total_errors=$((total_errors + service_tracebacks))
        critical_found=true
    else
        log_success "  Python Tracebacks/Exceptions: 0"
    fi

    # Warn if multiple restarts detected
    if [ $restart_count -gt 3 ]; then
        log_warning "  Restart loop detected: $restart_count restarts in logs"
        restart_loop_detected=true
    fi

    # Display sample of ERROR messages if any exist
    if [ $service_errors -gt 0 ]; then
        log_info "  Sample ERROR messages:"
        local error_samples
        error_samples=$(echo "$raw_logs" | grep -E "(ERROR|CRITICAL)" | head -3 || true)
        echo "$error_samples" | while read -r line; do
            log_info "    > $line"
        done
    fi

    # Display sample of TRACEBACK messages if any exist
    if [ $service_tracebacks -gt 0 ]; then
        log_info "  Sample Traceback lines:"
        local traceback_samples
        traceback_samples=$(echo "$raw_logs" | grep -E "(Traceback|Exception)" | head -2 || true)
        echo "$traceback_samples" | while read -r line; do
            log_info "    > $line"
        done
    fi

    return 0
}

# ===== DETECT SPECIFIC ERROR PATTERNS =====

check_connection_errors() {
    log_info "Checking for connection/network errors..."

    if [ "${DRY_RUN:-false}" = true ]; then
        log_info "[DRY-RUN] Would check for connection errors"
        return 0
    fi

    local connection_errors=0

    for service in "${SERVICES_ARRAY[@]}"; do
        local logs
        logs=$(ssh "$PROD_SERVER" "journalctl -u '$service' -n $LOG_LINES --no-pager 2>/dev/null" || echo "")

        local service_conn_errors
        service_conn_errors=$(echo "$logs" | grep -cE "(Connection refused|connection reset|Connection timeout|timed out|refused)" || true)

        if [ $service_conn_errors -gt 0 ]; then
            log_warning "Service $service has $service_conn_errors connection errors"
            connection_errors=$((connection_errors + service_conn_errors))
        fi
    done

    if [ $connection_errors -gt 0 ]; then
        log_warning "Total connection errors found: $connection_errors"
    else
        log_success "No connection errors detected"
    fi

    return 0
}

check_timeout_errors() {
    log_info "Checking for timeout errors..."

    if [ "${DRY_RUN:-false}" = true ]; then
        log_info "[DRY-RUN] Would check for timeout errors"
        return 0
    fi

    local timeout_errors=0

    for service in "${SERVICES_ARRAY[@]}"; do
        local logs
        logs=$(ssh "$PROD_SERVER" "journalctl -u '$service' -n $LOG_LINES --no-pager 2>/dev/null" || echo "")

        local service_timeout_errors
        service_timeout_errors=$(echo "$logs" | grep -cE "(timeout|Timeout|TIMEOUT|timed out)" || true)

        if [ $service_timeout_errors -gt 0 ]; then
            log_warning "Service $service has $service_timeout_errors timeout errors"
            timeout_errors=$((timeout_errors + service_timeout_errors))
        fi
    done

    if [ $timeout_errors -gt 0 ]; then
        log_warning "Total timeout errors found: $timeout_errors"
    else
        log_success "No timeout errors detected"
    fi

    return 0
}

# ===== GENERATE REPORT =====

generate_summary_report() {
    log_section "========== LOG VERIFICATION SUMMARY =========="

    log_info "Total ERROR/CRITICAL messages: $total_errors"
    log_info "Total WARNING messages: $total_warnings"

    if [ "$restart_loop_detected" = true ]; then
        log_warning "Service restart loops detected - services may be crashing repeatedly"
    fi

    if [ "$critical_found" = true ]; then
        log_error "CRITICAL ISSUES FOUND - Review error logs immediately"
        return 1
    else
        log_success "No critical errors or tracebacks found in logs"
        return 0
    fi
}

# ===== MAIN EXECUTION =====

log_section "========== PHASE 5.7: SYSTEMD LOG VERIFICATION =========="

log_info "Starting systemd log verification..."

if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would verify:"
    log_info "  - Systemd logs for all configured services"
    log_info "  - Error/Critical messages (last $LOG_LINES lines)"
    log_info "  - Python tracebacks and exceptions"
    log_info "  - Connection and timeout errors"
    log_info "  - Service restart patterns"
    exit 0
fi

# Analyze each service's logs
log_info "Analyzing service logs..."
for service in "${SERVICES_ARRAY[@]}"; do
    if analyze_service_logs "$service"; then
        log_success "Completed analysis for $service"
    else
        log_warning "Some issues found for $service (see details above)"
    fi
done

# Check for specific error patterns
log_info "Checking for specific error patterns..."
check_connection_errors
check_timeout_errors

# Generate summary and determine exit code
log_info "Generating summary report..."
if generate_summary_report; then
    log_success "Log verification phase completed successfully"
    exit 0
else
    log_error "Log verification phase completed with CRITICAL ISSUES"
    exit 1
fi
