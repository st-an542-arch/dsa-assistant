/**
 * Контракты backend в одном месте.
 *
 * Значения синхронизированы с Pydantic-схемами, value objects, ErrorCode и
 * SseEvent. Тест tests/test_frontend_contracts.py сверяет их автоматически.
 */

export const API_PREFIX = "/api";

export const ROUTES = Object.freeze({
  register: "/auth/register",
  login: "/auth/login",
  logout: "/auth/logout",
  me: "/users/me",
  chats: "/chats",
  trash: "/chats/trash",
  restore: "/chats/{chat_id}/restore",
  chat: "/chats/{chat_id}",
  messages: "/chats/{chat_id}/messages",
  stream: "/chats/{chat_id}/messages/stream",
});

const fill = (template, values) =>
  template.replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(String(values[key])));

export const ENDPOINTS = Object.freeze({
  register: ROUTES.register,
  login: ROUTES.login,
  logout: ROUTES.logout,
  me: ROUTES.me,
  chats: ROUTES.chats,
  trash: ROUTES.trash,
  restore: (chatId) => fill(ROUTES.restore, { chat_id: chatId }),
  chat: (chatId) => fill(ROUTES.chat, { chat_id: chatId }),
  messages: (chatId, query = "") => `${fill(ROUTES.messages, { chat_id: chatId })}${query}`,
  stream: (chatId) => fill(ROUTES.stream, { chat_id: chatId }),
});

export const SSE_EVENTS = Object.freeze({
  QUEUED: "queued",
  QUEUE_POSITION: "queue_position",
  GENERATION_STARTED: "generation_started",
  DELTA: "delta",
  COMPLETED: "completed",
  FAILED: "failed",
});

export const LIMITS = Object.freeze({
  LOGIN_MIN: 3,
  LOGIN_MAX: 50,
  USER_NAME_MIN: 1,
  USER_NAME_MAX: 50,
  PASSWORD_MIN: 8,
  PASSWORD_MAX: 128,
  CHAT_TITLE_MAX: 255,
  CHAT_TITLE_PREVIEW: 44,
  MESSAGE_MAX: 8000,
  MESSAGE_PAGE_SIZE: 100,
  MESSAGE_HISTORY_MAX: 600,
  HISTORY_TURNS: 20,
});

export const LOGIN_PATTERN_SOURCE = "^[A-Za-z0-9_.-]+$";
export const LOGIN_PATTERN = new RegExp(LOGIN_PATTERN_SOURCE);

export const DEFAULT_CHAT_TITLE = "Новый диалог";
export const ASSISTANT_NAME = "Нова";

export const ERROR_CODES = Object.freeze({
  VALIDATION_ERROR: "validation_error",
  NOT_FOUND: "not_found",
  CONFLICT: "conflict",
  PERMISSION_DENIED: "permission_denied",
  AUTHENTICATION_FAILED: "authentication_failed",
  INVALID_TOKEN: "invalid_token",
  QUEUE_FULL: "queue_full",
  QUEUE_TIMEOUT: "queue_timeout",
  ASSISTANT_UNAVAILABLE: "assistant_unavailable",
  SERVICE_UNAVAILABLE: "service_unavailable",
  INTERNAL_ERROR: "internal_error",
});

export const CONTRACTS = Object.freeze({
  apiPrefix: API_PREFIX,
  routes: ROUTES,
  sseEvents: SSE_EVENTS,
  limits: LIMITS,
  errorCodes: ERROR_CODES,
  defaultChatTitle: DEFAULT_CHAT_TITLE,
  assistantName: ASSISTANT_NAME,
  loginPattern: LOGIN_PATTERN_SOURCE,
});