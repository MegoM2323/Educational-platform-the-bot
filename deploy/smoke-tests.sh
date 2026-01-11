#!/bin/bash

################################################################################
# PHASE 5.5: API Smoke Tests
#
# Performs critical API endpoint tests to verify deployment readiness
# Tests: health endpoint (critical), login endpoint, admin endpoint
# Includes retry logic and response time validation
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER

# Configuration
readonly API_PORT="${API_PORT:-8000}"
readonly API_BASE_URL="http://localhost:${API_PORT}"
readonly MAX_RETRIES=3
readonly RETRY_DELAY=2
readonly RESPONSE_TIME_THRESHOLD=5

if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would perform:"
    log_info "  - POST /api/login (invalid creds - expect 401)"
    log_info "  - GET /api/health (expect 200 or 202) - CRITICAL"
    log_info "  - GET /admin (expect 200 or 302)"
    log_info "  - Max retries: $MAX_RETRIES with ${RETRY_DELAY}s delay"
    log_info "  - Response time threshold: ${RESPONSE_TIME_THRESHOLD}s"
    exit 0
fi

# ===== HELPER FUNCTIONS =====

test_endpoint_with_retry() {
    local method="$1"
    local endpoint="$2"
    local expected_codes="$3"
    local description="$4"
    local data="${5:-}"

    local attempt=0
    local response_code
    local response_time

    log_info "Testing $description ($method $endpoint)..."

    while [ $attempt -lt "$MAX_RETRIES" ]; do
        attempt=$((attempt + 1))

        # Prepare curl command (with -L to follow redirects)
        local curl_cmd="curl -s -L -w '\n%{http_code}\n%{time_total}' --max-time $RESPONSE_TIME_THRESHOLD"

        if [ "$method" = "POST" ]; then
            curl_cmd="$curl_cmd -X POST"
            if [ -n "$data" ]; then
                curl_cmd="$curl_cmd -H 'Content-Type: application/json' -d '$data'"
            fi
        elif [ "$method" = "GET" ]; then
            curl_cmd="$curl_cmd -X GET"
        fi

        curl_cmd="$curl_cmd '${API_BASE_URL}${endpoint}'"

        local output
        output=$(ssh "$PROD_SERVER" "$curl_cmd" 2>&1) || output=""

        # Parse response
        local response_code=""
        local response_time=""

        if [ -n "$output" ]; then
            # Last line is time_total, second to last is status code
            response_time=$(echo "$output" | tail -1 | tr -d '\n')
            response_code=$(echo "$output" | tail -2 | head -1 | tr -d '\n')
        fi

        # Validate response code
        if [ -n "$response_code" ] && echo "$expected_codes" | grep -q "$response_code"; then
            # Check response time
            if [ -n "$response_time" ]; then
                # Convert time to integer milliseconds for comparison
                local time_ms=$(echo "$response_time * 1000" | bc 2>/dev/null || echo "0")
                local threshold_ms=$((RESPONSE_TIME_THRESHOLD * 1000))

                if (( $(echo "$response_time < $RESPONSE_TIME_THRESHOLD" | bc -l) )); then
                    log_success "$description returned $response_code (${response_time}s)"
                    return 0
                else
                    log_warning "$description: response time ${response_time}s exceeds threshold ${RESPONSE_TIME_THRESHOLD}s"
                    return 0
                fi
            else
                log_success "$description returned $response_code"
                return 0
            fi
        fi

        # Retry or fail
        if [ $attempt -lt "$MAX_RETRIES" ]; then
            log_info "  Retry $attempt/$MAX_RETRIES in ${RETRY_DELAY}s..."
            sleep "$RETRY_DELAY"
        fi
    done

    log_error "$description failed after $MAX_RETRIES attempts (got: $response_code, expected: $expected_codes)"
    return 1
}

test_health_endpoint() {
    log_info "Testing health endpoint (CRITICAL)..."

    if test_endpoint_with_retry "GET" "/api/health" "200|202" "Health endpoint check"; then
        log_success "Health endpoint is operational (CRITICAL TEST PASSED)"
        return 0
    else
        log_error "Health endpoint CRITICAL FAILURE - deployment not ready"
        return 1
    fi
}

test_login_endpoint() {
    log_info "Testing login endpoint..."

    local invalid_creds='{"username":"nonexistent_user_12345","password":"wrong_password"}'

    if test_endpoint_with_retry "POST" "/api/login" "401|400|403" "Login endpoint (invalid creds)" "$invalid_creds"; then
        log_success "Login endpoint is responding (invalid creds properly rejected)"
        return 0
    else
        log_warning "Login endpoint test failed or returned unexpected status"
        return 0
    fi
}

test_admin_endpoint() {
    log_info "Testing admin endpoint..."

    if test_endpoint_with_retry "GET" "/admin" "200|302|301" "Admin endpoint check"; then
        log_success "Admin endpoint is accessible or redirects properly"
        return 0
    else
        log_warning "Admin endpoint test failed"
        return 0
    fi
}

# ===== MAIN EXECUTION =====

log_section "Starting API Smoke Tests (Phase 5.5)"

failed=false

# Critical test: Health endpoint
if ! test_health_endpoint; then
    failed=true
fi

# Non-critical tests
if ! test_login_endpoint; then
    log_warning "Login endpoint test failed but continuing"
fi

if ! test_admin_endpoint; then
    log_warning "Admin endpoint test failed but continuing"
fi

# Final result
log_section "API Smoke Tests Complete"

if [ "$failed" = true ]; then
    log_error "CRITICAL: Health endpoint test failed - deployment not ready"
    exit 1
fi

log_success "All critical smoke tests passed"
exit 0
