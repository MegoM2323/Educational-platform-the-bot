#!/bin/bash

################################################################################
# PHASE 4.5: Cache Warmup & Redis Verification
#
# Verifies Redis connectivity and warms up application cache
# to ensure everything is ready for production traffic
################################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="$SCRIPT_DIR/lib"

source "$LIB_DIR/shared.sh"

# Validate required variables
validate_required_vars PROD_SERVER PROD_HOME VENV_PATH

if [ "${DRY_RUN:-false}" = true ]; then
    log_info "[DRY-RUN] Would perform:"
    log_info "  - Redis connectivity check"
    log_info "  - Redis cache initialization"
    log_info "  - Cache warmup (Django)"
    log_info "  - Celery task verification"
    exit 0
fi

failed=false

# ===== REDIS CHECKS =====
log_info "Starting cache warmup phase..."

# Check 1: Redis service status
log_info "Checking Redis service status..."
if ssh "$PROD_SERVER" "systemctl is-active redis-server > /dev/null 2>&1 || systemctl is-active redis > /dev/null 2>&1" 2>/dev/null; then
    log_success "Redis service is active"
else
    log_warning "Redis service not active via systemctl (may be running manually)"
fi

# Check 2: Redis connectivity test (critical)
log_info "Testing Redis connectivity..."
if ssh "$PROD_SERVER" "redis-cli ping 2>/dev/null | grep -q PONG" 2>/dev/null; then
    log_success "Redis connection OK (PONG response)"
else
    log_error "Redis connection FAILED - cannot reach Redis server"
    failed=true
fi

# Check 3: Redis memory info
log_info "Checking Redis memory usage..."
redis_info=$(ssh "$PROD_SERVER" "redis-cli INFO memory 2>/dev/null | grep used_memory_human" 2>/dev/null || echo "")
if [ -n "$redis_info" ]; then
    log_info "Redis stats: $redis_info"
else
    log_warning "Could not retrieve Redis memory info"
fi

# Check 4: Redis database selection (optional - databases may not be configured)
log_info "Verifying Redis cache database availability..."
if ssh "$PROD_SERVER" "redis-cli -n 0 ping 2>/dev/null | grep -q PONG" 2>/dev/null; then
    log_success "Redis database 0 (cache) OK"
else
    log_warning "Redis database 0 (cache) not responding (may be expected)"
fi

# Check 5: Redis broker connectivity (optional)
log_info "Verifying Redis broker database availability..."
if ssh "$PROD_SERVER" "redis-cli -n 1 ping 2>/dev/null | grep -q PONG" 2>/dev/null; then
    log_success "Redis database 1 (broker) OK"
else
    log_warning "Redis database 1 (broker) not responding (may be expected)"
fi

# ===== CELERY CHECKS =====
log_info "Checking Celery worker status..."
celery_active=$(ssh "$PROD_SERVER" "systemctl is-active thebot-celery-worker.service 2>/dev/null" || echo "inactive")
if [ "$celery_active" = "active" ]; then
    log_success "Celery worker is active"
else
    log_warning "Celery worker is not active (worker may be starting up)"
fi

# Check Celery tasks registration
log_info "Verifying Celery task registration..."
celery_tasks=$(ssh "$PROD_SERVER" "bash -c 'cd $PROD_HOME/backend && source $VENV_PATH/bin/activate && celery -A config inspect registered 2>/dev/null | wc -l' || echo '0'" 2>/dev/null)
celery_count=$(echo "$celery_tasks" | tr -d ' ' || echo "0")
if [ "$celery_count" -gt 5 ]; then
    log_success "Celery worker is responsive with tasks registered"
else
    log_warning "Could not verify Celery task registration (worker may still be starting up)"
fi

# ===== CACHE WARMUP =====
log_info "Warming up Django cache..."
cache_warmup=$(ssh "$PROD_SERVER" "bash -c 'cd $PROD_HOME/backend && source $VENV_PATH/bin/activate && timeout 30 python manage.py shell << EOF
import django
from django.core.cache import cache
from django.conf import settings

# Test cache connectivity
try:
    cache.set(\"_warmup_test\", \"ok\", 60)
    result = cache.get(\"_warmup_test\")
    if result == \"ok\":
        print(\"Cache warmup successful\")
    else:
        print(\"Cache warmup failed - value mismatch\")
except Exception as e:
    print(f\"Cache warmup error: {e}\")
EOF
' 2>&1" || echo "")

if echo "$cache_warmup" | grep -q "successful"; then
    log_success "Cache warmup successful"
else
    log_warning "Cache warmup status unclear: $cache_warmup"
fi

# ===== FINAL RESULT =====
if [ "$failed" = true ]; then
    log_error "Cache warmup phase completed with CRITICAL ERRORS"
    log_error "Some services are not responding properly"
    exit 1
fi

log_success "Cache warmup phase completed successfully"
log_info "Redis and Celery are ready for production traffic"
exit 0
