/**
 * Token Storage Service - SECURITY FIXED
 *
 * ✅ SECURITY FIX: Access token stored ONLY in memory (not localStorage)
 * ✅ Refresh token stored in httpOnly cookie (backend managed)
 * ✅ XSS-safe: tokens cannot be accessed via document.cookie or localStorage
 *
 * Architecture:
 * - Access Token (15-30 min): In memory only, lost on reload
 * - Refresh Token (7 days): httpOnly cookie, managed by backend
 * - Page Reload: Try to fetch new token from /api/auth/refresh-token/
 */

import { logger } from '@/utils/logger';

/**
 * In-memory token storage - cleared on page reload
 * This prevents XSS attacks from stealing tokens via localStorage
 */
class TokenStorageImpl {
  private accessToken: string | null = null;
  private tokenExpiry: number | null = null;

  /**
   * Save access token to memory only (not localStorage)
   * Refresh token is managed by backend via httpOnly cookie
   */
  saveTokens(accessToken: string, _refreshToken?: string): void {
    if (typeof window === 'undefined') {
      logger.warn('[tokenStorage.saveTokens] window is undefined, skipping save');
      return;
    }

    try {
      // Store access token in memory only
      this.accessToken = accessToken;

      // Parse token expiry (JWT exp claim)
      try {
        const payload = JSON.parse(atob(accessToken.split('.')[1]));
        if (payload.exp) {
          this.tokenExpiry = payload.exp * 1000; // Convert to milliseconds
        } else {
          // Default: 30 minutes if no exp claim
          this.tokenExpiry = Date.now() + (30 * 60 * 1000);
        }
      } catch {
        // Default: 30 minutes if token parsing fails
        this.tokenExpiry = Date.now() + (30 * 60 * 1000);
      }

      logger.debug('[tokenStorage.saveTokens]', {
        accessTokenLength: accessToken.length,
        expiresIn: this.tokenExpiry ? (this.tokenExpiry - Date.now()) / 1000 / 60 : 'unknown',
        note: 'Token stored in memory only (not localStorage), refresh token in httpOnly cookie'
      });
    } catch (error) {
      logger.error('[tokenStorage.saveTokens] Failed to save tokens:', {
        error: String(error),
        errorType: error instanceof Error ? error.name : 'unknown'
      });
    }
  }

  /**
   * Get both access and refresh tokens
   * Access token: from memory
   * Refresh token: from httpOnly cookie (returned in Set-Cookie header)
   */
  getTokens(): { accessToken: string | null; refreshToken: string | null } {
    if (typeof window === 'undefined') {
      return { accessToken: null, refreshToken: null };
    }

    // Access token from memory
    const accessToken = this.accessToken;

    // Refresh token: we cannot access httpOnly cookies from JavaScript
    // It's automatically sent by browser in requests (Set-Cookie header)
    // If we need refresh token data in JS, backend should return it separately
    const refreshToken = null;

    if (accessToken) {
      logger.debug('[tokenStorage.getTokens]', {
        hasAccessToken: true,
        accessTokenLength: accessToken.length,
        source: 'memory'
      });
    }

    return { accessToken, refreshToken };
  }

  /**
   * Clear all tokens from memory
   * Refresh token cookie is cleared by backend via logout endpoint
   */
  clearTokens(): void {
    if (typeof window === 'undefined') return;

    this.accessToken = null;
    this.tokenExpiry = null;

    logger.debug('[tokenStorage.clearTokens] Tokens cleared from memory');
  }

  /**
   * Get only access token from memory
   */
  getAccessToken(): string | null {
    if (typeof window === 'undefined') return null;
    return this.accessToken;
  }

  /**
   * Get only refresh token
   * Note: Cannot access httpOnly cookies from JavaScript
   * Refresh token is automatically sent in requests by browser
   */
  getRefreshToken(): string | null {
    // httpOnly cookies cannot be accessed from JavaScript
    // This always returns null - refresh token is managed by backend
    return null;
  }

  /**
   * Check if token is expired
   */
  isTokenExpired(): boolean {
    if (!this.tokenExpiry) return true;
    return Date.now() >= this.tokenExpiry;
  }

  /**
   * Get time until token expires (in milliseconds)
   */
  getTimeUntilExpiry(): number | null {
    if (!this.tokenExpiry) return null;
    const timeLeft = this.tokenExpiry - Date.now();
    return timeLeft > 0 ? timeLeft : null;
  }

  /**
   * Check if token should be refreshed (expires in 5 minutes)
   */
  shouldRefreshToken(): boolean {
    if (!this.accessToken || !this.tokenExpiry) return false;
    const refreshThreshold = 5 * 60 * 1000; // 5 minutes
    return (this.tokenExpiry - Date.now()) < refreshThreshold;
  }
}

// Export singleton instance
export const tokenStorage = new TokenStorageImpl();
