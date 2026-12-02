/**
 * Заголовок диалога по началу первого запроса.
 *
 * Соответствует domain/chat/value_objects.py: значение по умолчанию и
 * максимальная длина берутся из контрактов backend.
 */

import { DEFAULT_CHAT_TITLE, LIMITS } from "../contracts.js";

const MIN_TITLE_LIMIT = 24;

/** Строит название диалога: нормализует пробелы и обрезает по границе слова. */
export function deriveChatTitle(text, { limit = LIMITS.CHAT_TITLE_PREVIEW } = {}) {
  const raw = String(text ?? "")
    .replace(/[\u0000-\u001f\u007f]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!raw) {
    return DEFAULT_CHAT_TITLE;
  }

  const max = Math.max(
    MIN_TITLE_LIMIT,
    Math.min(Number(limit) || LIMITS.CHAT_TITLE_PREVIEW, LIMITS.CHAT_TITLE_MAX),
  );
  if (raw.length <= max) {
    return raw;
  }

  const slice = raw.slice(0, max);
  const spaceIndex = slice.lastIndexOf(" ");
  let body = slice;
  if (spaceIndex >= Math.floor(max * 0.5)) {
    body = slice.slice(0, spaceIndex);
  }
  body = body.replace(/[\s,;:.\-–—]+$/u, "");
  return `${body}…`;
}

export { DEFAULT_CHAT_TITLE };