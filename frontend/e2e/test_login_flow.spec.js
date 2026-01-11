import { test, expect } from '@playwright/test';
import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const TEST_USERS = [
  {
    email: 'student@test.com',
    password: 'TestPass123',
    username: 'student@test.com',
    role: 'Student'
  },
  {
    email: 'teacher@test.com',
    password: 'TestPass123',
    username: 'teacher@test.com',
    role: 'Teacher'
  },
  {
    email: 'parent@test.com',
    password: 'TestPass123',
    username: 'parent@test.com',
    role: 'Parent'
  },
  {
    email: 'tutor@test.com',
    password: 'TestPass123',
    username: 'tutor@test.com',
    role: 'Tutor'
  },
  {
    email: 'admin@test.com',
    password: 'TestPass123',
    username: 'admin@test.com',
    role: 'Admin'
  }
];

const FRONTEND_URL = 'http://localhost:8080';
const BACKEND_URL = 'http://127.0.0.1:8000';

test.describe('Frontend Login Flow Tests', () => {
  TEST_USERS.forEach(user => {
    test(`Login as ${user.role} (${user.email})`, async ({ page }) => {
      const results = {
        role: user.role,
        email: user.email,
        loginSuccessful: false,
        dashboardLoaded: false,
        apiEndpointsUsed: [],
        consoleErrors: [],
        screenshots: []
      };

      // Collect console messages
      const consoleMessages = [];
      page.on('console', msg => consoleMessages.push({
        type: msg.type(),
        text: msg.text(),
        location: msg.location()
      }));

      // Capture network requests
      const networkRequests = [];
      page.on('request', request => {
        const url = request.url();
        if (url.includes('/api/')) {
          networkRequests.push({
            method: request.method(),
            url: url,
            timestamp: new Date().toISOString()
          });
        }
      });

      try {
        // Step 1: Navigate to frontend
        console.log(`\n[${user.role}] Navigating to ${FRONTEND_URL}`);
        await page.goto(FRONTEND_URL, { waitUntil: 'domcontentloaded' });

        // Wait for login page to load
        const loginForm = page.locator('form, [role="form"]').first();
        await loginForm.waitFor({ timeout: 10000 }).catch(() => null);

        // Step 2: Check if we're on login page
        const pageTitle = await page.title();
        console.log(`[${user.role}] Current page title: ${pageTitle}`);
        expect(pageTitle).toContain('THE BOT');

        // Step 3: Fill login form
        console.log(`[${user.role}] Filling login form with email: ${user.email}`);

        // Get email and password inputs
        const emailInput = page.locator('input').filter({ has: page.locator('label:has-text("Email")') }).first();
        const passwordInput = page.locator('input[placeholder="Password"]');

        await emailInput.fill(user.email);
        await passwordInput.fill(user.password);

        // Step 4: Submit login form
        console.log(`[${user.role}] Submitting login form`);
        const submitButton = page.locator('button:has-text("Войти")').first();
        await submitButton.click();

        // Step 5: Wait for redirect and dashboard load
        console.log(`[${user.role}] Waiting for dashboard to load`);
        await page.waitForNavigation({ waitUntil: 'domcontentloaded' }).catch(() => null);
        await page.waitForTimeout(2000); // Additional wait for app initialization

        // Check if login was successful by looking for auth-specific elements
        const dashboardContent = page.locator('[data-testid="dashboard"], main, .dashboard, [class*="dashboard"]').first();
        const isLoggedIn = await dashboardContent.isVisible().catch(() => false);

        results.loginSuccessful = isLoggedIn;

        if (isLoggedIn) {
          console.log(`[${user.role}] Dashboard loaded successfully`);
          results.dashboardLoaded = true;

          // Take screenshot of dashboard
          const screenshotPath = path.join('/tmp', `login_${user.role.toLowerCase()}_dashboard.png`);
          await page.screenshot({ path: screenshotPath, fullPage: true });
          results.screenshots.push(screenshotPath);

          // Check for admin panel if admin user
          if (user.role === 'Admin') {
            const adminPanel = page.locator('[class*="admin"], [data-testid="admin"]').first();
            const adminAccessible = await adminPanel.isVisible().catch(() => false);
            results.adminPanelAccessible = adminAccessible;
            console.log(`[${user.role}] Admin panel accessible: ${adminAccessible}`);
          }
        } else {
          console.log(`[${user.role}] Dashboard not visible, checking current URL`);
          console.log(`[${user.role}] Current URL: ${page.url()}`);
        }

        // Step 6: Filter API endpoints called
        results.apiEndpointsUsed = networkRequests
          .filter(req => req.url.includes('/api/'))
          .map(req => new URL(req.url).pathname)
          .filter((value, index, self) => self.indexOf(value) === index); // Unique

        // Check for /api/v1/ usage (should not be used after fix)
        const v1Endpoints = results.apiEndpointsUsed.filter(endpoint => endpoint.includes('/api/v1/'));
        results.usesV1API = v1Endpoints.length > 0;
        if (v1Endpoints.length > 0) {
          console.log(`[${user.role}] WARNING: Using /api/v1/ endpoints: ${v1Endpoints.join(', ')}`);
        }

        // Step 7: Check for console errors
        const errors = consoleMessages.filter(msg => msg.type === 'error');
        results.consoleErrors = errors.map(e => e.text);
        if (errors.length > 0) {
          console.log(`[${user.role}] Console errors found:`);
          errors.forEach(err => console.log(`  - ${err.text}`));
        }

        console.log(`\n[${user.role}] Test Summary:`);
        console.log(`  Login Successful: ${results.loginSuccessful}`);
        console.log(`  Dashboard Loaded: ${results.dashboardLoaded}`);
        console.log(`  API Endpoints Used: ${results.apiEndpointsUsed.join(', ')}`);
        console.log(`  Console Errors: ${results.consoleErrors.length}`);

      } catch (error) {
        console.error(`[${user.role}] Test failed with error:`, error.message);
        results.error = error.message;

        // Take screenshot of error state
        const screenshotPath = path.join('/tmp', `login_${user.role.toLowerCase()}_error.png`);
        try {
          await page.screenshot({ path: screenshotPath, fullPage: true });
          results.screenshots.push(screenshotPath);
        } catch (e) {
          console.error(`[${user.role}] Could not take screenshot:`, e.message);
        }
      }

      // Save results to JSON for reporting
      const resultsPath = path.join('/tmp', `login_test_${user.role.toLowerCase()}.json`);
      fs.writeFileSync(resultsPath, JSON.stringify(results, null, 2));
      console.log(`[${user.role}] Results saved to ${resultsPath}`);

      // Assertions
      expect(results.loginSuccessful).toBe(true);
      expect(results.dashboardLoaded).toBe(true);
      expect(results.usesV1API).toBe(false);
    });
  });
});
