/**
import { logger } from '@/utils/logger';
 * Утилиты для безопасного парсинга JSON
 */

export interface SafeJsonResult<T = any> {
  success: boolean;
  data?: T;
  error?: string;
}

/**
 * Безопасно парсит JSON из Response
 */
export async function safeJsonParse<T = any>(
  response: Response,
  defaultValue?: T
): Promise<SafeJsonResult<T>> {
  try {
    // DEBUG: Log response details
    const status = response.status;
    const ok = response.ok;
    const statusText = response.statusText;
    const contentType = response.headers.get('content-type');
    const contentLength = response.headers.get('content-length');

    logger.debug('[safeJsonParse] Response details:', {
      status,
      ok,
      statusText,
      contentType,
      contentLength,
      headers: Array.from(response.headers.entries()).reduce((acc: any, [key, val]) => ({
        ...acc,
        [key]: val
      }), {})
    });

    // Проверяем статус ответа
    if (!response.ok) {
      logger.error('[safeJsonParse] Response not ok:', {
        status,
        statusText,
        url: response.url
      });
      return {
        success: false,
        error: `HTTP ${response.status}: ${response.statusText}`,
        data: defaultValue
      };
    }

    // Обработка 204 No Content и других статусов без тела ответа
    if (response.status === 204 || response.status === 205) {
      logger.debug('[safeJsonParse] No content response:', { status });
      return {
        success: true,
        data: defaultValue as T
      };
    }

    // Проверяем Content-Type
    if (contentType && !contentType.includes('application/json') && !contentType.includes('text/json')) {
      logger.warn(`[safeJsonParse] Unexpected content type: ${contentType}`);
    }

    // Получаем текст ответа
    const text = await response.text();

    // DEBUG: Log response text
    logger.debug('[safeJsonParse] Response text received:', {
      length: text.length,
      isEmpty: !text.trim(),
      firstChars: text.substring(0, 100),
      lastChars: text.substring(Math.max(0, text.length - 50))
    });

    // Проверяем, что текст не пустой
    if (!text.trim()) {
      logger.debug('[safeJsonParse] Empty response body for 200 OK');
      // Пустой ответ для успешного запроса считаем успехом (например, DELETE без тела)
      return {
        success: true,
        data: defaultValue as T
      };
    }

    // Парсим JSON
    let data: T;
    try {
      data = JSON.parse(text);
      logger.debug('[safeJsonParse] JSON parse successful:', {
        type: typeof data,
        isArray: Array.isArray(data),
        keys: typeof data === 'object' && !Array.isArray(data) ? Object.keys(data as any) : 'N/A'
      });
    } catch (parseError) {
      logger.error('[safeJsonParse] JSON.parse() failed:', {
        error: parseError instanceof Error ? parseError.message : String(parseError),
        textToParse: text.substring(0, 200)
      });
      throw parseError;
    }

    return {
      success: true,
      data
    };

  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : 'Unknown JSON parse error';
    const errorType = error?.constructor?.name || 'Unknown';

    logger.error('[safeJsonParse] Exception caught:', {
      error: errorMessage,
      type: errorType,
      stack: error instanceof Error ? error.stack : 'No stack'
    });

    return {
      success: false,
      error: errorMessage,
      data: defaultValue
    };
  }
}

/**
 * Безопасно парсит JSON из строки
 */
export function safeJsonStringParse<T = any>(
  text: string,
  defaultValue?: T
): SafeJsonResult<T> {
  try {
    if (!text || !text.trim()) {
      return {
        success: false,
        error: 'Empty string',
        data: defaultValue
      };
    }

    const data = JSON.parse(text);
    
    return {
      success: true,
      data
    };

  } catch (error) {
    logger.error('JSON string parse error:', error);
    
    return {
      success: false,
      error: error instanceof Error ? error.message : 'Unknown JSON parse error',
      data: defaultValue
    };
  }
}

/**
 * Проверяет, является ли строка валидным JSON
 */
export function isValidJson(text: string): boolean {
  try {
    JSON.parse(text);
    return true;
  } catch {
    return false;
  }
}

/**
 * Безопасно сериализует данные в JSON
 */
export function safeJsonStringify(data: any, defaultValue: string = '{}'): string {
  try {
    return JSON.stringify(data);
  } catch (error) {
    logger.error('JSON stringify error:', error);
    return defaultValue;
  }
}
