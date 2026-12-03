/**
 * HTTP-клиент API: REST/JSON и SSE-поток.
 *
 * Сессия хранится в HttpOnly-cookie, поэтому токен не передаётся вручную.
 * Пути и параметры берутся из contracts.js, DTO — из dto.js.
 */

import { API_PREFIX, ENDPOINTS } from "../contracts.js";
import { authPayload } from "../dto.js";

const MAX_ERROR_TEXT = 400;

export class ApiError extends Error {
  constructor(message, { status = 0, code = "unknown", details = [] } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = Array.isArray(details) ? details : [];
  }

  get isUnauthorized() {
    return this.status === 401;
  }

  get isUnavailable() {
    return this.status === 503;
  }

  get isNetwork() {
    return this.code === "network_error";
  }
}

async function readPayload(response) {
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    return { message: text.slice(0, MAX_ERROR_TEXT) };
  }
}

function describeValidation(details) {
  if (!Array.isArray(details) || details.length === 0) {
    return "";
  }
  return details
    .map((detail) => {
      const location = Array.isArray(detail?.loc) ? detail.loc.slice(-1)[0] : "";
      const message = typeof detail?.msg === "string" ? detail.msg : "";
      return [location, message].filter(Boolean).join(": ");
    })
    .filter(Boolean)
    .slice(0, 3)
    .join("; ");
}

export class ApiClient {
  constructor({ baseUrl = API_PREFIX, onUnauthorized = () => {} } = {}) {
    this.baseUrl = String(baseUrl || API_PREFIX).replace(/\/+$/, "");
    this.onUnauthorized = onUnauthorized;
  }

  async request(path, { method = "GET", body, signal, handleUnauthorized = true } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }

    let response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal,
        credentials: "same-origin",
        cache: "no-store",
      });
    } catch (error) {
      if (error?.name === "AbortError") {
        throw error;
      }
      throw new ApiError("Сервер недоступен. Проверьте соединение и попробуйте ещё раз.", {
        code: "network_error",
      });
    }

    if (response.status === 204) {
      return null;
    }

    const payload = await readPayload(response);

    if (!response.ok) {
      const validation = describeValidation(payload?.details);
      const message =
        payload?.message ||
        `Запрос завершился ошибкой ${response.status}${response.statusText ? ` (${response.statusText})` : ""}`;
      const error = new ApiError(validation ? `${message}: ${validation}` : message, {
        status: response.status,
        code: payload?.code || "http_error",
        details: payload?.details,
      });
      if (error.isUnauthorized && handleUnauthorized) {
        this.onUnauthorized(error);
      }
      throw error;
    }

    return payload;
  }

  login({ login, password }) {
    return this.request(ENDPOINTS.login, {
      method: "POST",
      body: { login, password },
      handleUnauthorized: false,
    });
  }

  register({ login, userName, password }) {
    return this.request(ENDPOINTS.register, {
      method: "POST",
      body: authPayload({ login, userName, password }),
      handleUnauthorized: false,
    });
  }

  logout() {
    return this.request(ENDPOINTS.logout, {
      method: "POST",
      handleUnauthorized: false,
    });
  }

  me({ probe = false } = {}) {
    return this.request(ENDPOINTS.me, { handleUnauthorized: !probe });
  }

  listChats() {
    return this.request(ENDPOINTS.chats);
  }

  createChat(title) {
    return this.request(ENDPOINTS.chats, {
      method: "POST",
      body: title ? { title } : {},
    });
  }

  listTrash() {
    return this.request(ENDPOINTS.trash);
  }

  restoreChat(chatId) {
    return this.request(ENDPOINTS.restore(chatId), { method: "POST" });
  }

  renameChat(chatId, title) {
    return this.request(ENDPOINTS.chat(chatId), {
      method: "PATCH",
      body: { title },
    });
  }

  deleteChat(chatId) {
    return this.request(ENDPOINTS.chat(chatId), { method: "DELETE" });
  }

  listMessages(chatId, { limit = 100, offset = 0 } = {}) {
    const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return this.request(ENDPOINTS.messages(chatId, `?${query}`));
  }

  /**
   * Открывает SSE-поток ответа ассистента.
   *
   * EventSource не подходит: нужен POST с телом, cookie отправляется
   * автоматически при credentials same-origin.
   */
  async openMessageStream(chatId, content, { signal } = {}) {
    const headers = {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    };

    let response;
    try {
      response = await fetch(`${this.baseUrl}${ENDPOINTS.stream(chatId)}`, {
        method: "POST",
        headers,
        body: JSON.stringify({ content }),
        signal,
        credentials: "same-origin",
        cache: "no-store",
      });
    } catch (error) {
      if (error?.name === "AbortError") {
        throw error;
      }
      throw new ApiError("Не удалось подключиться к потоку ответа.", {
        code: "network_error",
      });
    }

    if (!response.ok) {
      const payload = await readPayload(response);
      const error = new ApiError(payload?.message || `Сервер вернул ${response.status}`, {
        status: response.status,
        code: payload?.code || "http_error",
        details: payload?.details,
      });
      if (error.isUnauthorized) {
        this.onUnauthorized(error);
      }
      throw error;
    }

    if (!response.body) {
      throw new ApiError("Браузер не поддерживает потоковое чтение ответа.", {
        code: "stream_unsupported",
      });
    }

    return response.body;
  }
}