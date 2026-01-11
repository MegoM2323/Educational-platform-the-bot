#!/bin/bash

################################################################################
# PHASE 5.8: SSL Certificate Verification
#
# Validates SSL certificates on production server:
# - Certificate file existence and readability
# - Expiry date (warn if < 30 days, error if expired)
# - CN/SAN validation against domain (the-bot.ru)
# - Certificate chain completeness
# - Private key permissions (600)
# - HTTPS connectivity test
# - Certificate issuer and validity info
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER DEPLOY_LOG

# Certificate locations
declare -a CERT_LOCATIONS=(
    "/etc/letsencrypt/live/the-bot.ru/cert.pem"
    "/etc/letsencrypt/live/the-bot.ru/privkey.pem"
    "/etc/letsencrypt/live/the-bot.ru/chain.pem"
    "/etc/letsencrypt/live/the-bot.ru/fullchain.pem"
)

DOMAIN="the-bot.ru"
DAYS_WARNING_THRESHOLD=30
EXIT_CODE=0

# ===== HELPER FUNCTIONS =====

check_cert_file() {
    local file="$1"
    local file_type="$2"

    log_info "Checking $file_type: $file"

    if ! ssh "$PROD_SERVER" "[ -f '$file' ]" 2>/dev/null; then
        log_error "Certificate file not found: $file"
        EXIT_CODE=1
        return 1
    fi

    if ! ssh "$PROD_SERVER" "[ -r '$file' ]" 2>/dev/null; then
        log_error "Certificate file not readable: $file"
        EXIT_CODE=1
        return 1
    fi

    log_success "Certificate file exists and readable: $file"
    return 0
}

check_cert_expiry() {
    local cert_file="$1"

    log_info "Checking certificate expiry date..."

    local expiry_date
    expiry_date=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -enddate 2>/dev/null | cut -d= -f2" 2>/dev/null) || {
        log_error "Failed to extract expiry date from certificate"
        EXIT_CODE=1
        return 1
    }

    if [ -z "$expiry_date" ]; then
        log_error "Could not determine certificate expiry date"
        EXIT_CODE=1
        return 1
    fi

    # Convert expiry date to seconds since epoch
    local expiry_epoch
    expiry_epoch=$(ssh "$PROD_SERVER" "date -d '$expiry_date' +%s 2>/dev/null" 2>/dev/null) || {
        log_error "Failed to parse expiry date: $expiry_date"
        EXIT_CODE=1
        return 1
    }

    local now_epoch
    now_epoch=$(ssh "$PROD_SERVER" "date +%s" 2>/dev/null) || {
        log_error "Failed to get current time"
        EXIT_CODE=1
        return 1
    }

    local days_left=$(( (expiry_epoch - now_epoch) / 86400 ))

    if [ "$days_left" -lt 0 ]; then
        log_error "Certificate is EXPIRED (expired $((-days_left)) days ago)"
        log_error "Expiry date: $expiry_date"
        EXIT_CODE=1
        return 1
    fi

    if [ "$days_left" -lt "$DAYS_WARNING_THRESHOLD" ]; then
        log_warning "Certificate expiring soon: $days_left days left (expires: $expiry_date)"
        log_warning "Certificate renewal recommended"
        # Don't set EXIT_CODE=1 for warning, just notify
    else
        log_success "Certificate valid for $days_left days (expires: $expiry_date)"
    fi

    return 0
}

check_cert_cn_san() {
    local cert_file="$1"
    local domain="$2"

    log_info "Validating certificate CN/SAN against domain: $domain"

    # Extract CN and SAN from certificate
    local subject_cn
    subject_cn=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -subject 2>/dev/null | grep -oP 'CN=\K[^,/]+' | head -1" 2>/dev/null) || true

    local san_entries
    san_entries=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -ext subjectAltName 2>/dev/null | grep -oP 'DNS:\K[^,]+' || true" 2>/dev/null) || true

    # Check if domain matches CN
    if [ -n "$subject_cn" ] && [ "$subject_cn" = "$domain" ]; then
        log_success "Certificate CN matches domain: $subject_cn"
        return 0
    fi

    # Check if domain is in SAN
    if echo "$san_entries" | grep -q "$domain"; then
        log_success "Certificate SAN matches domain: $domain"
        return 0
    fi

    # If neither CN nor SAN matches, it's an error
    log_error "Certificate CN/SAN does not match domain: $domain"
    log_error "  CN: ${subject_cn:-not found}"
    log_error "  SAN entries: ${san_entries:-none}"
    EXIT_CODE=1
    return 1
}

check_cert_chain() {
    local fullchain_file="$1"
    local chain_file="$2"

    log_info "Verifying certificate chain completeness..."

    if ! ssh "$PROD_SERVER" "[ -f '$fullchain_file' ]" 2>/dev/null; then
        log_error "Full chain file not found: $fullchain_file"
        EXIT_CODE=1
        return 1
    fi

    # Count certificates in fullchain (should be > 1 for a complete chain)
    local cert_count
    cert_count=$(ssh "$PROD_SERVER" "grep -c 'BEGIN CERTIFICATE' '$fullchain_file' 2>/dev/null || echo 0" 2>/dev/null) || true

    if [ "$cert_count" -lt 2 ]; then
        log_warning "Certificate chain may be incomplete: only $cert_count certificate(s) in fullchain"
    else
        log_success "Certificate chain complete: $cert_count certificate(s)"
    fi

    return 0
}

check_private_key_permissions() {
    local key_file="$1"

    log_info "Checking private key permissions..."

    local perms
    perms=$(ssh "$PROD_SERVER" "stat -c '%a' '$key_file' 2>/dev/null" 2>/dev/null) || {
        log_error "Failed to get permissions for private key: $key_file"
        EXIT_CODE=1
        return 1
    }

    if [ "$perms" = "600" ]; then
        log_success "Private key permissions correct: $perms"
        return 0
    else
        log_warning "Private key permissions not ideal: $perms (should be 600)"
        # Don't set EXIT_CODE=1, just warn
        return 0
    fi
}

test_https_connectivity() {
    local domain="$1"
    local port="${2:-443}"

    log_info "Testing HTTPS connectivity to $domain:$port..."

    if ssh "$PROD_SERVER" "curl -s --max-time 10 --insecure https://$domain:$port > /dev/null 2>&1" 2>/dev/null; then
        log_success "HTTPS connectivity OK: $domain:$port"
        return 0
    else
        log_warning "HTTPS connectivity test failed: $domain:$port (may be due to firewall or service not running)"
        # Don't set EXIT_CODE=1 for connectivity warning
        return 0
    fi
}

get_cert_info() {
    local cert_file="$1"

    log_info "Getting certificate information..."

    local issuer
    issuer=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -issuer 2>/dev/null | sed 's/^issuer=//' || echo 'unknown'" 2>/dev/null) || true

    local subject
    subject=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -subject 2>/dev/null | sed 's/^subject=//' || echo 'unknown'" 2>/dev/null) || true

    local not_before
    not_before=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -dates 2>/dev/null | grep notBefore | cut -d= -f2 || echo 'unknown'" 2>/dev/null) || true

    local not_after
    not_after=$(ssh "$PROD_SERVER" "openssl x509 -in '$cert_file' -noout -dates 2>/dev/null | grep notAfter | cut -d= -f2 || echo 'unknown'" 2>/dev/null) || true

    log_section "Certificate Information"
    log_info "Subject:     $subject"
    log_info "Issuer:      $issuer"
    log_info "Valid from:  $not_before"
    log_info "Valid until: $not_after"

    return 0
}

# ===== MAIN EXECUTION =====

log_section "SSL Certificate Verification (Phase 5.8)"

# DRY_RUN mode support
if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would verify:"
    log_info "  - SSL certificate files existence and readability"
    log_info "  - Certificate expiry date"
    log_info "  - CN/SAN domain validation"
    log_info "  - Certificate chain completeness"
    log_info "  - Private key permissions"
    log_info "  - HTTPS connectivity"
    log_info "  - Certificate information and validity"
    exit 0
fi

# Verify SSH connection
if ! check_ssh_connection; then
    log_error "SSH connection failed to $PROD_SERVER"
    exit 1
fi

# Check all certificate files exist and are readable
log_section "1. Checking certificate file existence and readability"
for cert_file in "${CERT_LOCATIONS[@]}"; do
    check_cert_file "$cert_file" "$(basename "$cert_file")" || true
done

# Check certificate expiry
log_section "2. Checking certificate expiry date"
check_cert_expiry "${CERT_LOCATIONS[0]}" || true

# Check CN/SAN validation
log_section "3. Validating certificate CN/SAN against domain"
check_cert_cn_san "${CERT_LOCATIONS[0]}" "$DOMAIN" || true

# Check certificate chain
log_section "4. Verifying certificate chain completeness"
check_cert_chain "${CERT_LOCATIONS[3]}" "${CERT_LOCATIONS[2]}" || true

# Check private key permissions
log_section "5. Checking private key permissions"
check_private_key_permissions "${CERT_LOCATIONS[1]}" || true

# Test HTTPS connectivity
log_section "6. Testing HTTPS connectivity"
test_https_connectivity "$DOMAIN" "443" || true

# Get certificate information
log_section "7. Certificate information"
get_cert_info "${CERT_LOCATIONS[0]}" || true

# Summary
log_section "SSL Verification Summary"

if [ "$EXIT_CODE" -eq 0 ]; then
    log_success "SSL certificate verification passed"
else
    log_error "SSL certificate verification found issues (see above)"
fi

exit "$EXIT_CODE"
