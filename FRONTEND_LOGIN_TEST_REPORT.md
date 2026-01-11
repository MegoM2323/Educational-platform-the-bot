# Frontend Login Flow - Test Report
**Date:** 2026-01-11
**Status:** CRITICAL ISSUE IDENTIFIED
**Test Environment:** http://127.0.0.1:8081 (Vite dev server on port 8081)

---

## Executive Summary

Login flow testing revealed a **CRITICAL BUG** that prevents user authentication:
- **API Endpoint:** CORRECT - Request goes to `/api/auth/login/` (no path injection)
- **Fatal Error:** `ReferenceError: logger is not defined` in errorHandlingService
- **Root Cause:** Incorrect module-level import of React hook in non-component service file
- **Impact:** Login fails silently with error handling exception

---

## Test Scenario

### Test Case: User Login Attempt
**Credentials:**
- Email: `student@test.com`
- Password: `TestPass123`

**Steps:**
1. Navigate to http://127.0.0.1:8081
2. Click "Войти" (Login) button
3. Fill in email and password
4. Click login button
5. Monitor network requests and console errors

---

## Findings

### 1. API Endpoint Analysis - PASSED ✓

**Network Request Captured:**
```
POST http://127.0.0.1:8081/api/auth/login/
Request Body: {"email":"student@test.com","password":"TestPass123"}
Response Status: 200 OK
```

**Verification:**
- ✓ Request goes to CORRECT path: `/api/auth/login/`
- ✓ NO path injection issue (not `/api/v1/auth/login/`)
- ✓ HTTP 200 response received
- ✓ Request/response flow is properly structured

**Conclusion:** API endpoint configuration is correct.

---

### 2. Error Handling - FAILED ✗

**Critical Console Error:**
```
[ERROR] 2026-01-11T15:12:48.016Z [App] [ERROR] [API Request] Request threw exception:
{
  url: "/api/auth/login/",
  endpoint: "/auth/login/",
  errorName: "ReferenceError",
  errorMessage: "logger is not defined",
  errorType: "network"
}

[ERROR] 2026-01-11T15:12:48.017Z [App] [ERROR] [API Request] Error classification:
{
  url: "/api/auth/login/",
  endpoint: "/auth/login/",
  isAbortError: false,
  isNetworkError: true,
  isJsonParseError: false
}
```

**Button State After Login Attempt:**
- Button changed to "Вход..." (Loading state)
- Button remained DISABLED
- No error notification displayed to user
- No redirect to dashboard
- Silent failure

---

## Root Cause Analysis

### The Bug: Circular Dependency & Module-Level Hook Import

**File:** `frontend/src/services/errorHandlingService.ts`

**Problematic Code (Line 6):**
```typescript
import { useNotifications } from '@/components/NotificationSystem';
```

**Why This Is Wrong:**
1. `useNotifications` is a React Hook
2. React hooks can ONLY be called from React components
3. Importing hooks at module level in a non-component service file causes initialization issues
4. This creates a circular dependency chain:
   - `unifiedClient.ts` imports `errorHandlingService`
   - `errorHandlingService` imports React hook from `NotificationSystem`
   - React hook tries to use React context
   - Module initialization order breaks

**Chain of Failure:**
```
unifiedClient.ts (login request)
  ↓ calls errorHandlingService.handleError()
  ↓ errorHandlingService tries to use logger
  ↓ logger reference is undefined due to module initialization issue
  ↓ ReferenceError: logger is not defined
  ✗ Login fails silently
```

### Actual Implementation Issue

In `errorHandlingService.ts`:
- Line 6: Imports `useNotifications` hook (NEVER USED)
- Line 25: Declares `notificationService` property (initialized to null)
- Line 41-43: Has `setNotificationService()` method to inject it later
- **Reality:** The import is unnecessary; service is injected via method call

**Why The Import Exists:**
Likely developer added it intending to use it, but then implemented proper dependency injection via `setNotificationService()` method instead.

---

## Console Messages Timeline

1. **Page Load:**
   ```
   [INFO] [Config] Using relative API path /api
   [INFO] [ApiClient] Initialized with config...
   ```

2. **Login Attempt:**
   ```
   [WARNING] [AuthContext] Initialization timeout after 5047ms...
   [WARNING] [API Request] No token available for request...
   ```

3. **Error Occurs:**
   ```
   [ERROR] [API Request] Request threw exception: {errorMessage: logger is not defined}
   [ERROR] [API Request] Error classification: {isNetworkError: true}
   ```

---

## Files Affected

### Primary Issue:
- **`frontend/src/services/errorHandlingService.ts`** (Line 6)
  - Problematic import: `import { useNotifications } from '@/components/NotificationSystem';`
  - **Fix:** Remove this line (it's never used)

### Affected By This Issue:
- **`frontend/src/integrations/api/unifiedClient.ts`** (Line 554)
  - Calls `errorHandlingService.handleError()` which fails
  - Once errorHandlingService is fixed, this will work correctly

### Related Files (For Context):
- `frontend/src/services/authService.ts` - Calls unifiedClient.login()
- `frontend/src/pages/Auth.tsx` - UI component that initiates login
- `frontend/src/utils/logger.ts` - Logger utility (correctly exported)

---

## Proposed Fix

### Solution: Remove Unused Import

**File:** `frontend/src/services/errorHandlingService.ts`

**Before (Line 1-7):**
```typescript
// Enhanced Error Handling Service
import { logger } from '@/utils/logger';
// Provides user-friendly error messages and recovery options

import { errorLoggingService } from './errorLoggingService';
import { useNotifications } from '@/components/NotificationSystem';  // ← REMOVE THIS LINE
```

**After (Line 1-7):**
```typescript
// Enhanced Error Handling Service
import { logger } from '@/utils/logger';
// Provides user-friendly error messages and recovery options

import { errorLoggingService } from './errorLoggingService';
```

**Why This Works:**
1. `useNotifications` is not used anywhere in the file
2. The `notificationService` property is properly initialized to null (Line 25)
3. It's set via `setNotificationService()` method when React component is ready (Line 41-43)
4. This is the correct pattern for injecting dependencies
5. Removing the import breaks the circular dependency

---

## Expected Outcome After Fix

### Before Fix:
```
User clicks Login
  ↓
Request sent to /api/auth/login/ ✓
  ↓
Response received 200 OK ✓
  ↓
errorHandlingService called (chain of code execution)
  ↓
logger is not defined ✗
  ↓
Login fails silently ✗
User sees "Вход..." button forever
```

### After Fix:
```
User clicks Login
  ↓
Request sent to /api/auth/login/ ✓
  ↓
Response received 200 OK ✓
  ↓
authService.login() processes token ✓
  ↓
User redirected to /dashboard ✓
Login successful ✓
```

---

## Test Results Summary

| Test | Result | Status |
|------|--------|--------|
| API endpoint path correctness | `/api/auth/login/` ✓ | PASS |
| Network request method | POST ✓ | PASS |
| HTTP response status | 200 OK ✓ | PASS |
| Request body format | Valid JSON ✓ | PASS |
| Error handling execution | ReferenceError: logger is not defined ✗ | **FAIL** |
| Login success redirect | Not reached | **FAIL** |
| User feedback | Silent failure, button stuck loading | **FAIL** |

---

## Recommendations

### Immediate Action Required:
1. Remove the problematic import from `errorHandlingService.ts`
2. Test login flow again
3. Verify user is redirected to dashboard
4. Check for any related circular dependency issues

### Best Practices for Future:
1. **Never import React hooks in non-component services**
2. Use dependency injection pattern (like `setNotificationService()`) for React-dependent code
3. Keep service files decoupled from React components
4. Lint configuration should warn about hooks imported outside React components

---

## Implementation Notes

**No backend changes needed** - The backend API is working correctly:
- Returns 200 OK status
- Provides token and user data
- Request path is correct

**Frontend-only issue** - The problem is entirely in the frontend error handling layer.

---

## Appendix: Console Output

### Full Error Stack:
```
[ERROR] 2026-01-11T15:12:48.016Z [App] [ERROR] [API Request] Request threw exception:
{
  url: "/api/auth/login/",
  endpoint: "/auth/login/",
  errorName: "ReferenceError",
  errorMessage: "logger is not defined",
  errorType: "network"
} @ http://127.0.0.1:8081/src/utils/logger.ts:48

[ERROR] 2026-01-11T15:12:48.017Z [App] [ERROR] [API Request] Error classification:
{
  url: "/api/auth/login/",
  endpoint: "/auth/login/",
  isAbortError: false,
  isNetworkError: true,
  isJsonParseError: false
} @ http://127.0.0.1:8081/src/utils/logger.ts:48
```

### Development Mode Logs:
```
[INFO] 2026-01-11T15:12:38.128Z [App] [Config] Using relative API path /api
[INFO] 2026-01-11T15:12:38.128Z [App] [ApiClient] Initialized with config: {baseURL: /api, timeout: 30000, ...}
```

---

**Report Generated:** 2026-01-11 at 15:12 UTC
**Test Duration:** ~10 seconds
**Environment:** Frontend Vite dev server + Backend Django API
**Browser:** Playwright (Chrome)
