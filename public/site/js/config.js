/**
 * Настройки отображения потокового ответа.
 *
 * CHARS_PER_SECOND — сколько видимых символов печатается за секунду.
 * ACCELERATE — ускорять ли печать при большом отставании от сети.
 * При ACCELERATE=false скорость постоянная: интервал = 1000 / CHARS_PER_SECOND мс.
 */

export const OUTPUT = Object.freeze({
  CHARS_PER_SECOND: 60,
  ACCELERATE: false,
});

export const TYPEWRITER_INTERVAL_MS = Math.round(1000 / OUTPUT.CHARS_PER_SECOND);