/**
 * Состояние диалогов, сообщений и черновиков.
 *
 * Сообщения и черновики хранятся отдельно для каждого диалога, поэтому
 * переключение не теряет ни историю, ни ввод. DTO backend преобразуются
 * в dto.js, здесь уже используется camelCase.
 */

import { DEFAULT_CHAT_TITLE } from "../contracts.js";
import { chatFromApi, messageFromApi } from "../dto.js";

export const DRAFT_CHAT_ID = "draft";

let localCounter = 0;

export function nextLocalKey() {
  localCounter += 1;
  return `local-${localCounter.toString(36)}-${Date.now().toString(36)}`;
}

export function createState() {
  return {
    user: null,
    chats: new Map(),
    order: [],
    hasCustomOrder: false,
    activeId: DRAFT_CHAT_ID,
    draft: createDraftChat(),
  };
}

export function createDraftChat() {
  return {
    id: DRAFT_CHAT_ID,
    title: DEFAULT_CHAT_TITLE,
    isDraft: true,
    loaded: true,
    loading: false,
    loadError: null,
    messages: [],
    draft: "",
    streaming: false,
    creating: false,
    status: null,
    lastError: null,
    scrollTop: null,
    createdAt: null,
    updatedAt: null,
    controller: null,
    typewriter: null,
  };
}

export function normalizeChat(raw) {
  const chat = chatFromApi(raw);
  return {
    ...chat,
    isDraft: false,
    loaded: false,
    loading: false,
    loadError: null,
    messages: [],
    draft: "",
    streaming: false,
    creating: false,
    status: null,
    lastError: null,
    scrollTop: null,
    controller: null,
    typewriter: null,
  };
}

/** Добавляет диалог сервера в состояние или обновляет существующий. */
export function ensureChat(state, raw) {
  const key = String(raw.id);
  const existing = state.chats.get(key);
  if (existing) {
    const fresh = chatFromApi(raw);
    existing.title = fresh.title;
    if (fresh.updatedAt) {
      existing.updatedAt = fresh.updatedAt;
    }
    return existing;
  }
  const chat = normalizeChat(raw);
  state.chats.set(key, chat);
  return chat;
}

export function getChat(state, chatId) {
  if (String(chatId) === DRAFT_CHAT_ID) {
    return state.draft;
  }
  return state.chats.get(String(chatId)) ?? null;
}

export function activeChat(state) {
  return getChat(state, state.activeId);
}

/** Возвращает идентификаторы диалогов в сохранённом порядке. */
export function orderedIds(state) {
  const ids = state.order.filter((id) => state.chats.has(id));
  for (const id of state.chats.keys()) {
    if (!ids.includes(id)) {
      ids.push(id);
    }
  }
  return ids;
}

export function orderedChats(state) {
  return orderedIds(state)
    .map((id) => state.chats.get(id))
    .filter(Boolean);
}

export function removeChatFromState(state, chatId) {
  const key = String(chatId);
  state.chats.delete(key);
  state.order = state.order.filter((id) => id !== key);
}

function compareMessages(a, b) {
  const left = Date.parse(a.createdAt ?? "") || 0;
  const right = Date.parse(b.createdAt ?? "") || 0;
  if (left !== right) {
    return left - right;
  }
  if (a.id == null && b.id != null) {
    return 1;
  }
  if (a.id != null && b.id == null) {
    return -1;
  }
  return (Number(a.id) || 0) - (Number(b.id) || 0);
}

/** Добавляет сообщение в локальный список диалога. */
export function addMessage(chat, message) {
  const entry = {
    key: message.key ?? nextLocalKey(),
    id: message.id ?? null,
    role: message.role,
    content: message.content ?? "",
    createdAt: message.createdAt ?? new Date().toISOString(),
    status: message.status ?? "sent",
    error: null,
    pending: Boolean(message.pending),
  };
  chat.messages.push(entry);
  chat.messages.sort(compareMessages);
  return entry;
}

/**
 * Объединяет историю сервера с локальными сообщениями.
 *
 * Сообщения сопоставляются по id, поэтому повторная загрузка истории
 * не создаёт дубликатов. При reconcile=true локальные копии, которые
 * сервер уже сохранил, удаляются.
 */
export function mergeServerMessages(chat, serverMessages, { reconcile = false } = {}) {
  const server = [];
  const serverKeys = new Set();

  for (const raw of Array.isArray(serverMessages) ? serverMessages : []) {
    if (!raw || raw.id == null) {
      continue;
    }
    const key = String(raw.id);
    if (serverKeys.has(key)) {
      continue;
    }
    serverKeys.add(key);
    const message = messageFromApi(raw);
    server.push({
      key: `srv-${key}`,
      id: message.id,
      role: message.role,
      content: String(message.content ?? ""),
      createdAt: message.createdAt ?? new Date().toISOString(),
      status: "sent",
      error: null,
      pending: false,
    });
  }

  const serverById = new Map(server.map((message) => [String(message.id), message]));
  const serverContent = new Set(server.map((message) => `${message.role}\u0000${message.content}`));

  const merged = [];
  const seen = new Set();

  for (const message of chat.messages) {
    if (message.id == null) {
      const duplicate =
        reconcile &&
        message.status !== "streaming" &&
        serverContent.has(`${message.role}\u0000${message.content}`);
      if (!duplicate) {
        merged.push(message);
      }
      continue;
    }
    const key = String(message.id);
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    const fresh = serverById.get(key);
    merged.push(fresh ? { ...message, ...fresh } : message);
  }

  for (const message of server) {
    const key = String(message.id);
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    merged.push(message);
  }

  merged.sort(compareMessages);
  chat.messages = merged;
  return chat.messages;
}

export function findMessage(chat, key) {
  return chat.messages.find((message) => message.key === key) ?? null;
}