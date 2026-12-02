/**
 * Настройки отображения потокового ответа.
 *
 * CHARS_PER_SECOND — базовая скорость: с неё начинается печать ответа.
 * DYNAMIC_SPEED — адаптивная скорость: чем больше текст отстаёт от сети,
 *   тем быстрее печатаются символы (с плавным сглаживанием).
 * MAX_CHARS_PER_SECOND — предел ускорения при сильном отставании.
 */

export const OUTPUT = Object.freeze({
  CHARS_PER_SECOND: 40,
  DYNAMIC_SPEED: true,
  MAX_CHARS_PER_SECOND: 250,
});

export const TYPEWRITER_INTERVAL_MS = Math.round(1000 / OUTPUT.CHARS_PER_SECOND);
export const TYPEWRITER_MIN_INTERVAL_MS = Math.round(1000 / OUTPUT.MAX_CHARS_PER_SECOND);