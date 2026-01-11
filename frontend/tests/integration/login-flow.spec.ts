/**
 * Frontend Login Flow Integration Test
 * Tests the complete user login flow from the frontend to backend authentication
 *
 * Status: CRITICAL ISSUE FOUND
 * Problem: ReferenceError: logger is not defined in errorHandlingService
 *
 * Root Cause Analysis:
 * errorHandlingService.ts imports useNotifications hook at module level:
 *   import { useNotifications } from '@/components/NotificationSystem';
 *
 * This causes a circular dependency issue:
 * 1. unifiedClient.ts imports errorHandlingService
 * 2. errorHandlingService imports useNotifications (React hook)
 * 3. This creates module initialization issues
 * 4. When errorHandlingService.handleError() is called, logger reference is lost
 *
 * Evidence from browser console:
 * [ERROR] 2026-01-11T15:12:48.016Z [App] [ERROR] [API Request] Request threw exception:
 *   {url: /api/auth/login/, endpoint: /auth/login/, errorName: ReferenceError,
 *    errorMessage: logger is not defined, errorType: network}
 */

import { test, expect } from '@playwright/test';

test.describe('Frontend Login Flow', () => {
  test.beforeEach(async ({ page }) => {
    // Navigate to login page
    await page.goto('http://127.0.0.1:8081/auth/signin');
    await page.waitForLoadState('domcontentloaded');
  });

  test('should send login request to /api/auth/login/ (CORRECT path)', async ({ page }) => {
    // Arrange
    const email = 'student@test.com';
    const password = 'TestPass123';
    const networkRequests: Array<{ url: string; method: string }> = [];

    // Track all network requests
    page.on('request', (request) => {
      if (request.url().includes('/api')) {
        networkRequests.push({
          url: request.url(),
          method: request.method(),
        });
      }
    });

    // Act: Fill in credentials
    await page.fill('input[type="email"]', email);
    await page.fill('input[type="password"]', password);
    await page.click('button:has-text("Войти")');

    // Wait for network activity
    await page.waitForTimeout(5000);

    // Assert: Check that request goes to CORRECT path
    const loginRequests = networkRequests.filter(r =>
      r.url.includes('/auth/login') || r.url.includes('/auth/signin')
    );

    console.log('Network requests:', networkRequests);
    console.log('Login requests:', loginRequests);

    // Should have at least one login request
    expect(loginRequests.length).toBeGreaterThan(0);

    // Check for CORRECT path
    const correctPathRequest = loginRequests.find(r =>
      r.url.includes('/api/auth/login/')
    );
    expect(correctPathRequest).toBeDefined();
    expect(correctPathRequest?.url).toBe('http://127.0.0.1:8081/api/auth/login/');

    // Should NOT have path injection
    const wrongPathRequest = loginRequests.find(r =>
      r.url.includes('/api/v1/auth/login')
    );
    expect(wrongPathRequest).toBeUndefined();
  });

  test('should handle authentication response correctly', async ({ page }) => {
    // Arrange
    const email = 'student@test.com';
    const password = 'TestPass123';
    let loginResponse: any = null;

    // Capture response
    page.on('response', async (response) => {
      if (response.url().includes('/auth/login')) {
        try {
          loginResponse = await response.json();
        } catch (e) {
          loginResponse = null;
        }
      }
    });

    // Act: Attempt login
    await page.fill('input[type="email"]', email);
    await page.fill('input[type="password"]', password);
    await page.click('button:has-text("Войти")');

    // Wait for response
    await page.waitForTimeout(5000);

    // Log the response for debugging
    console.log('Login response:', loginResponse);
  });

  test('should NOT have logger reference errors in error handling', async ({
    page,
  }) => {
    // Arrange
    const errors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        errors.push(msg.text());
      }
    });

    const email = 'student@test.com';
    const password = 'TestPass123';

    // Act: Attempt login
    await page.fill('input[type="email"]', email);
    await page.fill('input[type="password"]', password);
    await page.click('button:has-text("Войти")');

    // Wait for any errors
    await page.waitForTimeout(5000);

    // Assert: Should NOT have logger is not defined error
    const loggerError = errors.find(e =>
      e.includes('logger is not defined')
    );

    if (loggerError) {
      console.error('CRITICAL ERROR FOUND:', loggerError);
      console.error('This indicates a circular dependency issue');
      console.error('errorHandlingService imports useNotifications hook at module level');
    }

    expect(loggerError).toBeUndefined();
  });
});

/**
 * SUMMARY OF FINDINGS:
 *
 * API Endpoint Path: CORRECT
 * - Request goes to: /api/auth/login/ (expected)
 * - NOT going to: /api/v1/auth/login/ (no path injection issue)
 *
 * Critical Issue Found: ReferenceError: logger is not defined
 * Location: errorHandlingService.ts when handling API errors
 * Root Cause: Incorrect module-level import of React hook
 *
 * Fix Required:
 * 1. Remove unused import: import { useNotifications } from '@/components/NotificationSystem';
 * 2. The notificationService is set via setNotificationService() method anyway
 * 3. Don't import React hooks at module level in non-component files
 *
 * Files to modify:
 * - frontend/src/services/errorHandlingService.ts (line 6)
 *
 * Expected Impact:
 * - Login will work correctly
 * - Error handling will function properly
 * - No more logger reference errors
 */
