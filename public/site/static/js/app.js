/**
 * DSA Assistant: интерфейс чата.
 *
 * Модуль связывает DOM с API: авторизация, список диалогов,
 * перетаскивание, потоковый ответ ассистента и посимвольный вывод.
 */

import { ApiClient, ApiError } from "./core/http.js";
import { createSseParser } from "./core/sse.js";
import { Typewriter } from "./core/typewriter.js";
import {
  DRAFT_CHAT_ID,
  activeChat,
  addMessage,
  createDraftChat,
  createState,
  ensureChat,
  getChat,
  mergeServerMessages,
  normalizeChat,
  orderedChats,
  orderedIds,
  removeChatFromState,
} from "./state/chats.js";
import { createOrderStore, mergeOrder, moveChat } from "./state/order.js";
import { deriveChatTitle } from "./domain/chat-title.js";
import { API_PREFIX, DEFAULT_CHAT_TITLE, LIMITS, SSE_EVENTS } from "./contracts.js";
import { OUTPUT, TYPEWRITER_INTERVAL_MS, TYPEWRITER_MIN_INTERVAL_MS } from "./config.js";
import { completedFromEvent, userFromApi } from "./dto.js";
import { createAuthFeature } from "./features/auth.js";

const MAX_MESSAGE_LENGTH = LIMITS.MESSAGE_MAX;
const PAGE_SIZE = LIMITS.MESSAGE_PAGE_SIZE;
const MAX_HISTORY_MESSAGES = LIMITS.MESSAGE_HISTORY_MAX;
const MAX_TITLE_LENGTH = LIMITS.CHAT_TITLE_MAX;

const ICONS = {
  chat: '<svg class="chat-row__icon" viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="M3.5 6A2.5 2.5 0 0 1 6 3.5h8A2.5 2.5 0 0 1 16.5 6v5a2.5 2.5 0 0 1-2.5 2.5H9.2L6 16.1v-2.6h-.1A2.5 2.5 0 0 1 3.5 11Z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>',
  dots: '<svg class="icon" viewBox="0 0 20 20" aria-hidden="true" focusable="false"><circle cx="4.6" cy="10" r="1.35" fill="currentColor"/><circle cx="10" cy="10" r="1.35" fill="currentColor"/><circle cx="15.4" cy="10" r="1.35" fill="currentColor"/></svg>',
};

const els = {};

let state = createState();
let orderStore = null;
let toastTimer = null;
let menuChatId = null;
let dragChatId = null;
let dropBeforeId = null;
let trash = createTrashState();

function createTrashState() {
  return { items: [], loaded: false, loading: false, open: false };
}

const storage = (() => {
  try {
    const probe = "dsa-assistant:probe";
    window.localStorage.setItem(probe, "1");
    window.localStorage.removeItem(probe);
    return window.localStorage;
  } catch {
    return null;
  }
})();

const api = new ApiClient({
  baseUrl: document.querySelector('meta[name="dsa-api-base"]')?.content || API_PREFIX,
  onUnauthorized: () => handleSessionExpired(),
});

const auth = createAuthFeature({
  api,
  els,
  enterApp,
  resetSession,
  showToast,
});

function cacheDom() {
  const ids = [
    "app", "boot", "auth", "auth-card", "auth-form", "auth-login", "auth-login-hint",
    "auth-password", "auth-password-toggle", "auth-user-name", "auth-user-name-field",
    "auth-submit", "auth-error",
    "auth-title", "auth-switch", "auth-switch-text",
    "sidebar", "chat-list", "list-caption", "chat-list-empty", "new-chat", "profile",
    "profile-initial", "profile-name", "logout", "menu-toggle", "scrim", "thread",
    "thread-inner", "welcome", "suggestions", "suggestions-block", "messages", "composer-form", "composer-input",
    "send-button", "chat-title", "chat-menu", "toast", "sr-status",
    "trash-toggle", "trash-count", "trash-panel", "trash-close", "trash-list", "trash-empty",
  ];
  for (const id of ids) {
    els[id.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = document.getElementById(id);
  }
}

function createIcon(name) {
  const template = document.createElement("template");
  template.innerHTML = ICONS[name] ?? "";
  return template.content.firstElementChild ?? document.createElement("span");
}

function announce(text) {
  if (els.srStatus) {
    els.srStatus.textContent = "";
    window.setTimeout(() => {
      els.srStatus.textContent = text;
    }, 30);
  }
}

function showToast(message, tone = "info", action = null) {
  if (!els.toast) {
    return;
  }
  els.toast.textContent = "";
  const text = document.createElement("span");
  text.textContent = message;
  els.toast.append(text);
  if (action) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "toast__action";
    button.textContent = action.label;
    button.addEventListener("click", () => {
      els.toast.hidden = true;
      action.onClick();
    });
    els.toast.append(button);
  }
  els.toast.classList.toggle("toast--error", tone === "error");
  els.toast.hidden = false;
  if (toastTimer) {
    window.clearTimeout(toastTimer);
  }
  toastTimer = window.setTimeout(
    () => {
      els.toast.hidden = true;
    },
    tone === "error" ? 6000 : action ? 10000 : 3600,
  );
}

function autosizeComposer() {
  if (!els.composerInput) {
    return;
  }
  els.composerInput.style.height = "auto";
  els.composerInput.style.height = `${Math.min(els.composerInput.scrollHeight, 220)}px`;
}

function updateComposerState() {
  const chat = activeChat(state);
  const busy = Boolean(chat?.streaming || chat?.creating);
  els.sendButton.disabled = !els.composerInput.value.trim() || busy;
  els.composerInput.placeholder = busy
    ? "Нова печатает ответ…"
    : "Спросите про алгоритмы, структуры данных или подготовку…";
  els.composerInput.setAttribute("aria-busy", String(busy));
}

function syncComposer() {
  const chat = activeChat(state);
  els.composerInput.value = chat?.draft ?? "";
  updateComposerState();
  autosizeComposer();
}

/* Безопасный вывод текста: только создание DOM-узлов, без innerHTML. */

const INLINE_PATTERN = /(`[^`\n]+`|\*\*[^*\n]+\*\*)/g;

function appendTextWithBreaks(target, text) {
  const lines = String(text).split("\n");
  lines.forEach((line, index) => {
    if (index > 0) {
      target.append(document.createElement("br"));
    }
    if (line) {
      target.append(document.createTextNode(line));
    }
  });
}

function appendInline(target, text) {
  let lastIndex = 0;
  for (const match of String(text).matchAll(INLINE_PATTERN)) {
    if (match.index > lastIndex) {
      appendTextWithBreaks(target, text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("`")) {
      const code = document.createElement("code");
      code.textContent = token.slice(1, -1);
      target.append(code);
    } else {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      target.append(strong);
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) {
    appendTextWithBreaks(target, text.slice(lastIndex));
  }
}

function appendPlainText(container, text) {
  const value = String(text ?? "");
  if (!value.trim()) {
    return;
  }
  for (const chunk of value.split(/\n{2,}/)) {
    if (!chunk.trim()) {
      continue;
    }
    const paragraph = document.createElement("p");
    appendInline(paragraph, chunk.replace(/^\n+|\n+$/g, ""));
    container.append(paragraph);
  }
}

/** Выводит текст с поддержкой блоков кода, `кода`, **жирного** и переносов. */
function appendRichText(container, text) {
  const parts = String(text ?? "").split("```");
  parts.forEach((part, index) => {
    if (index % 2 === 1) {
      const newline = part.indexOf("\n");
      const codeText = newline === -1 ? part : part.slice(newline + 1);
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      code.textContent = codeText.replace(/\n$/, "");
      pre.append(code);
      container.append(buildCodeBlock(code));
    } else {
      appendPlainText(container, part);
    }
  });
}

/** Оборачивает блок кода в контейнер с кнопкой копирования. */
function buildCodeBlock(code) {
  const wrapper = document.createElement("div");
  wrapper.className = "code-block";

  const button = document.createElement("button");
  button.type = "button";
  button.className = "code-copy";
  button.textContent = "Копировать";
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(code.textContent ?? "");
      button.textContent = "Скопировано";
      window.setTimeout(() => {
        button.textContent = "Копировать";
      }, 1600);
    } catch {
      showToast("Не удалось скопировать код.", "error");
    }
  });

  wrapper.append(button, code.parentElement ?? code);
  return wrapper;
}

/* Авторизация вынесена в features/auth.js */

async function enterApp(user) {
  let rawProfile = user;
  if (!rawProfile) {
    try {
      rawProfile = await api.me();
    } catch {
      auth.setError("Не удалось получить профиль. Войдите снова.");
      return;
    }
  }
  const profile = userFromApi(rawProfile);

  abortAllStreams();
  state = createState();
  state.user = profile;
  orderStore = createOrderStore(storage, profile.id ?? profile.login ?? "guest");

  const displayName = profile.userName || profile.login || "Пользователь";
  els.profileInitial.textContent = displayName.trim().charAt(0).toUpperCase() || "?";
  els.profileName.textContent = displayName;
  els.profile.title = [profile.userName, profile.login ? "(" + profile.login + ")" : ""]
    .filter(Boolean)
    .join(" ");

  els.auth.hidden = true;
  els.authPassword.value = "";
  els.app.hidden = false;
  if (els.boot) {
    els.boot.hidden = true;
  }
  auth.setError("");

  try {
    await refreshChats();
  } catch (error) {
    if (!(error instanceof ApiError && error.isUnauthorized)) {
      showToast(error?.message || "Не удалось загрузить список диалогов.", "error");
    }
  }

  trash = createTrashState();
  if (els.trashToggle) {
    els.trashToggle.hidden = false;
  }
  void loadTrash();

  state.activeId = DRAFT_CHAT_ID;
  renderSidebar();
  renderThread({ anchor: "bottom" });
  syncComposer();
  announce("Вы вошли как " + displayName);
  if (window.matchMedia("(min-width: 881px)").matches) {
    els.composerInput.focus();
  }
}

async function refreshChats() {
  const list = await api.listChats();
  const ids = [];
  for (const raw of Array.isArray(list) ? list : []) {
    if (!raw || raw.id == null) {
      continue;
    }
    const chat = ensureChat(state, raw);
    ids.push(String(chat.id));
  }
  for (const key of [...state.chats.keys()]) {
    if (!ids.includes(key)) {
      state.chats.delete(key);
    }
  }
  const saved = orderStore?.load() ?? null;
  state.hasCustomOrder = Array.isArray(saved);
  state.order = mergeOrder(saved, ids);
  renderSidebar();
}

function abortAllStreams() {
  for (const chat of [state.draft, ...state.chats.values()]) {
    if (!chat) {
      continue;
    }
    if (chat.controller) {
      chat.controller.abort();
      chat.controller = null;
    }
    chat.typewriter?.stop();
    chat.typewriter = null;
    chat.streaming = false;
  }
}

function handleSessionExpired() {
  auth.handleSessionExpired();
}

function resetSession({ message = "", announcement = "" } = {}) {
  abortAllStreams();
  state = createState();
  orderStore = null;
  hideMenu();
  closeSidebar();
  els.app.hidden = true;
  els.auth.hidden = false;
  trash = createTrashState();
  renderTrash();
  if (els.boot) {
    els.boot.hidden = true;
  }
  els.composerInput.value = "";
  els.authPassword.value = "";
  auth.setMode("login");
  auth.setError(message);
  if (announcement) {
    announce(announcement);
  }
  els.authLogin.focus();
}

/* Список диалогов */

function cssEscape(value) {
  if (window.CSS && typeof window.CSS.escape === "function") {
    return window.CSS.escape(String(value));
  }
  return String(value).replace(/["\\]/g, "\\$&");
}

function isToday(value) {
  if (!value) {
    return false;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return false;
  }
  const now = new Date();
  return (
    date.getDate() === now.getDate() &&
    date.getMonth() === now.getMonth() &&
    date.getFullYear() === now.getFullYear()
  );
}

function renderSidebar() {
  els.chatList.textContent = "";
  const chats = orderedChats(state);

  if (String(state.activeId) === DRAFT_CHAT_ID) {
    els.chatList.append(buildChatRow(state.draft));
  }
  for (const chat of chats) {
    els.chatList.append(buildChatRow(chat));
  }

  els.chatListEmpty.hidden = chats.length > 0 || String(state.activeId) === DRAFT_CHAT_ID;
  els.listCaption.textContent = chats.some((chat) => isToday(chat.updatedAt)) ? "Сегодня" : "Диалоги";
}

function buildChatRow(chat) {
  const row = document.createElement("div");
  row.className = "chat-row";
  row.dataset.chatId = String(chat.id);
  row.setAttribute("role", "listitem");
  if (String(chat.id) === String(state.activeId)) {
    row.classList.add("is-active");
    row.setAttribute("aria-current", "true");
  }
  if (chat.isDraft) {
    row.classList.add("chat-row--draft");
  }
  row.draggable = !chat.isDraft;

  const main = document.createElement("button");
  main.type = "button";
  main.className = "chat-row__main";
  main.dataset.action = "open";
  main.append(createIcon("chat"));

  const title = document.createElement("span");
  title.className = "chat-row__title";
  title.textContent = chat.title;
  title.title = chat.title;
  main.append(title);

  if (chat.streaming) {
    const badge = document.createElement("span");
    badge.className = "chat-row__badge";
    badge.title = "Ассистент отвечает";
    badge.setAttribute("aria-label", "Идёт ответ");
    main.append(badge);
  }

  row.append(main);

  if (!chat.isDraft) {
    const menu = document.createElement("button");
    menu.type = "button";
    menu.className = "chat-row__menu";
    menu.dataset.action = "menu";
    menu.setAttribute("aria-label", `Действия с диалогом «${chat.title}»`);
    menu.setAttribute("aria-haspopup", "menu");
    menu.append(createIcon("dots"));
    row.append(menu);
  }

  return row;
}

/* Контекстное меню диалога */

function hideMenu() {
  if (!els.menu) {
    return;
  }
  els.menu.hidden = true;
  menuChatId = null;
}

function openChatMenu(chatId, anchor) {
  const chat = getChat(state, chatId);
  if (!chat || chat.isDraft || !anchor) {
    return;
  }
  menuChatId = String(chat.id);

  const ids = orderedIds(state);
  const index = ids.indexOf(menuChatId);
  const up = els.menu.querySelector('[data-menu-action="up"]');
  const down = els.menu.querySelector('[data-menu-action="down"]');
  up.disabled = index <= 0;
  down.disabled = index < 0 || index >= ids.length - 1;

  els.menu.hidden = false;
  const rect = anchor.getBoundingClientRect();
  const menuRect = els.menu.getBoundingClientRect();
  const left = Math.min(
    Math.max(8, rect.right - menuRect.width),
    Math.max(8, window.innerWidth - menuRect.width - 8),
  );
  let top = rect.bottom + 6;
  if (top + menuRect.height > window.innerHeight - 8) {
    top = Math.max(8, rect.top - menuRect.height - 6);
  }
  els.menu.style.left = `${left}px`;
  els.menu.style.top = `${top}px`;
  up.focus({ preventScroll: true });
}

async function onMenuAction(action) {
  const chatId = menuChatId;
  hideMenu();
  if (!chatId) {
    return;
  }
  if (action === "rename") {
    startRename(chatId);
  } else if (action === "up") {
    moveBy(chatId, -1);
  } else if (action === "down") {
    moveBy(chatId, 1);
  } else if (action === "delete") {
    await deleteChat(chatId);
  }
}

function startRename(chatId) {
  const chat = getChat(state, chatId);
  const row = els.chatList.querySelector(
    `.chat-row[data-chat-id="${cssEscape(String(chatId))}"]`,
  );
  if (!chat || chat.isDraft || !row) {
    return;
  }

  row.classList.add("is-renaming");
  row.draggable = false;
  const main = row.querySelector(".chat-row__main");

  const input = document.createElement("input");
  input.className = "chat-row__input";
  input.type = "text";
  input.value = chat.title;
  input.maxLength = MAX_TITLE_LENGTH;
  input.setAttribute("aria-label", "Новое название диалога");
  main.replaceChildren(input);
  input.focus();
  input.select();

  let finished = false;
  const finish = async (save) => {
    if (finished) {
      return;
    }
    finished = true;
    const next = input.value.replace(/\s+/g, " ").trim();

    if (!save || !next || next === chat.title) {
      renderSidebar();
      return;
    }

    const previous = chat.title;
    chat.title = next;
    renderSidebar();

    try {
      const updated = await api.renameChat(chat.id, next);
      if (updated?.title) {
        chat.title = updated.title;
      }
      renderSidebar();
      announce(`Диалог переименован: ${chat.title}`);
    } catch (error) {
      chat.title = previous;
      renderSidebar();
      if (!(error instanceof ApiError && error.isUnauthorized)) {
        showToast(error?.message || "Не удалось переименовать диалог.", "error");
      }
    }
  };

  input.addEventListener("click", (event) => event.stopPropagation());
  input.addEventListener("keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Enter") {
      event.preventDefault();
      void finish(true);
    } else if (event.key === "Escape") {
      event.preventDefault();
      void finish(false);
    }
  });
  input.addEventListener("blur", () => {
    void finish(true);
  });
}

async function deleteChat(chatId) {
  const chat = getChat(state, chatId);
  if (!chat || chat.isDraft) {
    return;
  }
  try {
    await api.deleteChat(chat.id);
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) {
      if (!(error instanceof ApiError && error.isUnauthorized)) {
        showToast(error?.message || "Не удалось удалить диалог.", "error");
      }
      return;
    }
  }

  chat.controller?.abort();
  chat.typewriter?.stop();
  removeChatFromState(state, chat.id);
  orderStore?.save(state.order);

  if (String(state.activeId) === String(chatId)) {
    state.activeId = DRAFT_CHAT_ID;
    state.draft = createDraftChat();
  }

  renderSidebar();
  renderThread({ anchor: "bottom" });
  syncComposer();
  void loadTrash();
  showToast("Диалог перемещён в корзину.", "info", {
    label: "Вернуть",
    onClick: () => void restoreTrashChat(chatId),
  });
  announce("Диалог перемещён в корзину.");
}

/* Корзина удалённых диалогов */

async function loadTrash() {
  if (trash.loading) {
    return;
  }
  trash.loading = true;
  try {
    const items = await api.listTrash();
    trash.items = Array.isArray(items) ? items : [];
    trash.loaded = true;
    renderTrash();
  } catch (error) {
    if (!(error instanceof ApiError && error.isUnauthorized)) {
      showToast(error?.message || "Не удалось загрузить корзину.", "error");
    }
  } finally {
    trash.loading = false;
  }
}

function formatDeletedAt(value) {
  const moment = new Date(value);
  if (Number.isNaN(moment.getTime())) {
    return "";
  }
  return moment.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function renderTrash() {
  if (!els.trashList) {
    return;
  }
  const count = trash.items.length;
  if (els.trashToggle) {
    els.trashToggle.hidden = Boolean(els.app?.hidden);
    els.trashToggle.classList.toggle("is-open", trash.open);
    els.trashToggle.setAttribute("aria-expanded", String(trash.open));
  }
  if (els.trashCount) {
    els.trashCount.textContent = String(count);
    els.trashCount.hidden = count === 0;
  }
  if (els.trashTitle) {
    els.trashTitle.textContent = count > 0 ? `Корзина · ${count}` : "Корзина";
  }
  if (els.trashPanel) {
    els.trashPanel.hidden = !trash.open;
  }

  els.trashList.textContent = "";
  for (const item of trash.items) {
    const row = document.createElement("div");
    row.className = "trash-item";
    row.dataset.chatId = String(item.id);

    const info = document.createElement("div");
    info.className = "trash-item__info";
    const title = document.createElement("p");
    title.className = "trash-item__title";
    title.textContent = item.title;
    title.title = item.title;
    const meta = document.createElement("p");
    meta.className = "trash-item__meta";
    meta.textContent = item.deletedAt ? `Удалён ${formatDeletedAt(item.deletedAt)}` : "";
    info.append(title, meta);

    const restore = document.createElement("button");
    restore.type = "button";
    restore.className = "trash-item__restore";
    restore.dataset.action = "restore";
    restore.dataset.chatId = String(item.id);
    restore.textContent = "Вернуть";

    row.append(info, restore);
    els.trashList.append(row);
  }
  if (els.trashEmpty) {
    els.trashEmpty.hidden = count > 0;
  }
}

function toggleTrash(forceOpen) {
  trash.open = typeof forceOpen === "boolean" ? forceOpen : !trash.open;
  renderTrash();
  if (trash.open) {
    void loadTrash();
  }
}

async function restoreTrashChat(chatId) {
  try {
    const restored = await api.restoreChat(chatId);
    trash.items = trash.items.filter((item) => String(item.id) !== String(chatId));
    renderTrash();
    const chat = ensureChat(state, restored);
    chat.loaded = false;
    state.order = [
      String(chat.id),
      ...state.order.filter((id) => id !== String(chat.id)),
    ];
    if (state.hasCustomOrder) {
      persistOrder();
    }
    renderSidebar();
    await openChat(chat.id);
    toggleTrash(false);
    showToast("Диалог восстановлен.");
    announce("Диалог восстановлен.");
  } catch (error) {
    if (!(error instanceof ApiError && error.isUnauthorized)) {
      showToast(error?.message || "Не удалось восстановить диалог.", "error");
    }
    void loadTrash();
  }
}

/* Порядок: клавиатура и перетаскивание */

function persistOrder() {
  orderStore?.save(state.order);
}

function moveBy(chatId, delta) {
  const ids = orderedIds(state);
  const index = ids.indexOf(String(chatId));
  const target = index + delta;
  if (index < 0 || target < 0 || target >= ids.length) {
    return;
  }
  state.order = moveChat(ids, chatId, target);
  state.hasCustomOrder = true;
  persistOrder();
  renderSidebar();
  announce(`Диалог перемещён на позицию ${target + 1} из ${ids.length}.`);
}

function ensureDropLine() {
  let line = els.chatList.querySelector(".chat-drop-line");
  if (!line) {
    line = document.createElement("div");
    line.className = "chat-drop-line";
    line.setAttribute("aria-hidden", "true");
  }
  return line;
}

function removeDropLine() {
  els.chatList.querySelector(".chat-drop-line")?.remove();
}

function cleanupDrag() {
  dragChatId = null;
  dropBeforeId = null;
  removeDropLine();
  for (const row of els.chatList.querySelectorAll(".chat-row.is-dragging")) {
    row.classList.remove("is-dragging");
  }
  els.chatList.classList.remove("is-dragging");
}

function onDragStart(event) {
  const row = event.target.closest?.(".chat-row");
  if (
    !row ||
    row.dataset.chatId === DRAFT_CHAT_ID ||
    event.target.closest(".chat-row__menu") ||
    event.target.closest("input")
  ) {
    event.preventDefault();
    return;
  }

  dragChatId = row.dataset.chatId;
  dropBeforeId = null;
  row.classList.add("is-dragging");
  els.chatList.classList.add("is-dragging");
  hideMenu();

  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = "move";
    try {
      event.dataTransfer.setData("text/plain", dragChatId);
    } catch {
      /* Некоторые браузеры запрещают setData вне dragstart. */
    }
  }
}

function onDragOver(event) {
  if (!dragChatId) {
    return;
  }
  event.preventDefault();
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = "move";
  }

  const rows = Array.from(
    els.chatList.querySelectorAll(".chat-row:not(.is-dragging):not(.chat-row--draft)"),
  );
  dropBeforeId = null;
  let anchor = null;
  for (const row of rows) {
    const rect = row.getBoundingClientRect();
    if (event.clientY < rect.top + rect.height / 2) {
      dropBeforeId = row.dataset.chatId;
      anchor = row;
      break;
    }
  }

  els.chatList.insertBefore(ensureDropLine(), anchor);

  const listRect = els.chatList.getBoundingClientRect();
  if (event.clientY - listRect.top < 28) {
    els.chatList.scrollTop -= 14;
  } else if (listRect.bottom - event.clientY < 28) {
    els.chatList.scrollTop += 14;
  }
}

function onDrop(event) {
  if (!dragChatId) {
    return;
  }
  event.preventDefault();

  const ids = orderedIds(state).filter((id) => id !== dragChatId);
  let index = dropBeforeId ? ids.indexOf(dropBeforeId) : ids.length;
  if (index < 0) {
    index = ids.length;
  }
  const reordered = [...ids.slice(0, index), dragChatId, ...ids.slice(index)];

  state.order = reordered;
  state.hasCustomOrder = true;
  persistOrder();
  cleanupDrag();
  renderSidebar();
  announce(`Диалог перемещён на позицию ${index + 1} из ${reordered.length}.`);
}

/* Лента сообщений */

function describeStatus(status) {
  if (!status) {
    return "Ассистент готовит ответ…";
  }
  if (status.kind === "queued") {
    return status.position > 1
      ? `Запрос в очереди: позиция ${status.position}`
      : "Запрос в очереди…";
  }
  if (status.kind === "generating") {
    return "Ассистент отвечает…";
  }
  return "Ассистент готовит ответ…";
}

function buildMessage(chat, message) {
  const article = document.createElement("article");
  article.className = `msg msg--${message.role}`;
  article.dataset.msgKey = message.key;

  const body = document.createElement("div");
  body.className = "msg__body";

  const isStreaming = message.role === "assistant" && message.status === "streaming";
  if (isStreaming) {
    const text = document.createElement("div");
    text.className = "msg__text";

    const content = document.createElement("span");
    content.className = "msg__content";
    content.textContent = message.content;

    const caret = document.createElement("span");
    caret.className = "msg__caret is-visible";
    caret.setAttribute("aria-hidden", "true");

    text.append(content, caret);
    body.append(text);

    if (!message.content) {
      const status = document.createElement("p");
      status.className = "msg__status";
      status.textContent = describeStatus(chat.status);
      body.append(status);
    }
  } else {
    const text = document.createElement("div");
    text.className = "msg__text msg__text--rich";
    if (message.content) {
      appendRichText(text, message.content);
    }
    body.append(text);
  }

  if (message.error) {
    const error = document.createElement("div");
    error.className = "msg__error";
    const paragraph = document.createElement("p");
    paragraph.textContent = message.error;
    error.append(paragraph);
    body.append(error);
  }

  article.append(body);
  return article;
}

function buildNotice(chat) {
  const notice = document.createElement("div");
  notice.className = "notice";

  const text = document.createElement("span");
  text.textContent = chat.lastError.message;
  notice.append(text);

  if (chat.lastError.kind === "reconcile") {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.action = "reload-history";
    button.textContent = "Обновить историю";
    notice.append(button);
  }

  return notice;
}

function paintAssistant(chat, message) {
  if (String(state.activeId) !== String(chat.id)) {
    return;
  }
  const article = els.messages.querySelector(
    `[data-msg-key="${cssEscape(message.key)}"]`,
  );
  if (!article) {
    return;
  }
  const content = article.querySelector(".msg__content");
  if (!content) {
    return;
  }
  content.textContent = message.content;

  if (message.content) {
    article.querySelector(".msg__caret")?.classList.add("is-visible");
    article.querySelector(".msg__status")?.remove();
  } else {
    const status = article.querySelector(".msg__status");
    if (status) {
      status.textContent = describeStatus(chat.status);
    }
  }

  const thread = els.thread;
  if (thread.scrollHeight - thread.scrollTop - thread.clientHeight < 140) {
    thread.scrollTop = thread.scrollHeight;
  }
}

function onDragEnd() {
  cleanupDrag();
}

/**
 * Стартовый экран: приветствие и подсказки видны только в пустом диалоге.
 * Класс is-empty поднимает композер к центру, как на стартовом экране DeepSeek.
 */
function setWelcomeState(visible) {
  els.welcome.hidden = !visible;
  els.threadInner.classList.toggle("is-empty", visible);
  if (els.suggestionsBlock) {
    els.suggestionsBlock.hidden = !visible;
  }
}

function renderThread({ anchor = "keep" } = {}) {
  const chat = activeChat(state);
  const thread = els.thread;
  const previousTop = thread.scrollTop;
  const wasNearBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 140;

  els.messages.textContent = "";
  els.chatTitle.textContent = chat ? (chat.isDraft ? DEFAULT_CHAT_TITLE : chat.title) : "";

  if (!chat) {
    setWelcomeState(false);
    return;
  }

  const hasMessages = chat.messages.length > 0;
  setWelcomeState(!hasMessages && !chat.loading && !Boolean(chat.loadError));

  if (chat.loading && !hasMessages) {
    const loading = document.createElement("p");
    loading.className = "thread-state";
    loading.textContent = "Загружаем историю диалога…";
    els.messages.append(loading);
  }

  if (chat.loadError) {
    const error = document.createElement("p");
    error.className = "thread-state thread-state--error";
    error.append(document.createTextNode(`Не удалось загрузить сообщения: ${chat.loadError} `));
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "text-button";
    retry.dataset.action = "reload-history";
    retry.textContent = "Повторить";
    error.append(retry);
    els.messages.append(error);
  }

  for (const message of chat.messages) {
    els.messages.append(buildMessage(chat, message));
  }

  if (chat.lastError) {
    els.messages.append(buildNotice(chat));
  }

  updateComposerState();

  window.requestAnimationFrame(() => {
    if (activeChat(state) !== chat) {
      return;
    }
    if (anchor === "bottom") {
      thread.scrollTop = thread.scrollHeight;
    } else if (anchor === "restore") {
      thread.scrollTop =
        typeof chat.scrollTop === "number" ? chat.scrollTop : thread.scrollHeight;
    } else if (wasNearBottom) {
      thread.scrollTop = thread.scrollHeight;
    } else {
      thread.scrollTop = previousTop;
    }
  });
}

async function loadHistory(chat, { reconcile = false, force = false } = {}) {
  if (!chat || chat.isDraft || chat.loading) {
    return;
  }
  if (chat.loaded && !force) {
    return;
  }

  chat.loading = true;
  chat.loadError = null;
  if (String(state.activeId) === String(chat.id) && chat.messages.length === 0) {
    renderThread({ anchor: "bottom" });
  }

  try {
    const collected = [];
    for (let offset = 0; offset < MAX_HISTORY_MESSAGES; offset += PAGE_SIZE) {
      const page = await api.listMessages(chat.id, { limit: PAGE_SIZE, offset });
      if (!Array.isArray(page) || page.length === 0) {
        break;
      }
      collected.push(...page);
      if (page.length < PAGE_SIZE) {
        break;
      }
    }
    mergeServerMessages(chat, collected, { reconcile });
    chat.loaded = true;
    if (reconcile) {
      chat.lastError = null;
    }
  } catch (error) {
    if (error instanceof ApiError && error.isUnauthorized) {
      return;
    }
    chat.loadError = error?.message || "неизвестная ошибка";
  } finally {
    chat.loading = false;
    if (String(state.activeId) === String(chat.id)) {
      renderThread({ anchor: chat.messages.length > 0 ? "keep" : "bottom" });
    }
  }
}

async function openChat(chatId) {
  const chat = getChat(state, chatId);
  if (!chat) {
    return;
  }
  const sameChat = String(state.activeId) === String(chatId);
  activateChat(chat.id);
  hideMenu();
  closeSidebar();
  renderSidebar();
  renderThread({ anchor: sameChat ? "keep" : "restore" });
  syncComposer();
  if (!chat.loaded && !chat.isDraft) {
    await loadHistory(chat);
  }
  if (window.matchMedia("(min-width: 881px)").matches) {
    els.composerInput.focus();
  }
}

async function createChatFromDraft(draft, text) {
  const session = state;
  draft.creating = true;
  updateComposerState();

  try {
    const created = await api.createChat(deriveChatTitle(text));
    if (state !== session) {
      return null;
    }
    const chat = normalizeChat(created);
    chat.loaded = true;
    chat.draft = "";

    state.chats.set(String(chat.id), chat);
    state.order = [
      String(chat.id),
      ...state.order.filter((id) => id !== String(chat.id)),
    ];
    if (state.draft === draft) {
      if (activeChat(state) === draft) {
        activateChat(chat.id);
      }
      state.draft = createDraftChat();
    }
    if (state.hasCustomOrder) {
      persistOrder();
    }
    return chat;
  } catch (error) {
    if (state !== session) {
      return null;
    }
    draft.creating = false;
    draft.draft = text;
    if (!(error instanceof ApiError && error.isUnauthorized)) {
      showToast(error?.message || "Не удалось создать диалог.", "error");
    }
    if (String(state.activeId) === DRAFT_CHAT_ID) {
      renderThread({ anchor: "keep" });
      syncComposer();
    }
    updateComposerState();
    return null;
  }
}

async function onSend(event) {
  event.preventDefault();
  const current = activeChat(state);
  if (!current || current.streaming || current.creating) {
    return;
  }

  const text = els.composerInput.value.trim();
  if (!text) {
    return;
  }
  if (text.length > MAX_MESSAGE_LENGTH) {
    showToast(`Сообщение длиннее ${MAX_MESSAGE_LENGTH} символов.`, "error");
    return;
  }

  els.composerInput.value = "";
  current.draft = "";
  autosizeComposer();

  let chat = current;
  if (current.isDraft) {
    chat = await createChatFromDraft(current, text);
    if (!chat) {
      return;
    }
  }

  chat.lastError = null;
  chat.scrollTop = null;

  const userMessage = addMessage(chat, {
    role: "user",
    content: text,
    status: "sending",
  });
  const assistantMessage = addMessage(chat, {
    role: "assistant",
    content: "",
    status: "streaming",
    pending: true,
  });

  chat.streaming = true;
  chat.status = { kind: "queued" };

  renderSidebar();
  if (activeChat(state) === chat) {
    renderThread({ anchor: "bottom" });
  }
  updateComposerState();

  void runStream(chat, text, userMessage, assistantMessage);
}

function finishStream(chat, userMessage, assistantMessage, payload) {
  const completed = completedFromEvent(payload);
  const assistant = completed.assistantMessage;
  const user = completed.userMessage;

  assistantMessage.finalContent = assistant?.content ?? assistantMessage.content;
  assistantMessage.finalId = assistant?.id ?? null;
  assistantMessage.finalCreatedAt = assistant?.createdAt ?? null;
  assistantMessage.completionReady = true;

  userMessage.status = "sent";
  if (user) {
    userMessage.id = user.id ?? userMessage.id;
    userMessage.content = user.content;
    userMessage.createdAt = user.createdAt;
  }

  if (activeChat(state) !== chat || !chat.typewriter || chat.typewriter.isIdle) {
    finalizeCompleted(chat, userMessage, assistantMessage);
  }
}

function finalizeCompleted(chat, userMessage, assistantMessage) {
  if (!assistantMessage.completionReady || assistantMessage.finalized) {
    return;
  }
  assistantMessage.finalized = true;

  const typewriter = chat.typewriter;
  typewriter?.stop();
  chat.typewriter = null;

  assistantMessage.content = assistantMessage.finalContent ?? assistantMessage.content;
  assistantMessage.status = "sent";
  assistantMessage.pending = false;
  if (assistantMessage.finalId != null) {
    assistantMessage.id = assistantMessage.finalId;
    assistantMessage.createdAt =
      assistantMessage.finalCreatedAt ?? assistantMessage.createdAt;
  }
  delete assistantMessage.finalContent;
  delete assistantMessage.finalId;
  delete assistantMessage.finalCreatedAt;

  chat.streaming = false;
  chat.creating = false;
  chat.status = null;
  chat.controller = null;
  chat.lastError = null;
  chat.updatedAt = new Date().toISOString();

  renderSidebar();
  if (String(state.activeId) === String(chat.id)) {
    renderThread({ anchor: "keep" });
  }
  updateComposerState();
}

function failStream(chat, userMessage, assistantMessage, payload) {
  const reason = payload?.message || "ассистент временно недоступен";

  chat.typewriter?.stop();
  chat.typewriter = null;
  chat.streaming = false;
  chat.status = null;
  chat.controller = null;
  chat.messages = chat.messages.filter(
    (message) => message !== userMessage && message !== assistantMessage,
  );
  chat.draft = userMessage.content;
  chat.lastError = {
    kind: "info",
    message: `Ответ не получен: ${reason}. Запрос возвращён в поле ввода — отправьте его ещё раз, когда будете готовы.`,
  };

  renderSidebar();
  if (String(state.activeId) === String(chat.id)) {
    renderThread({ anchor: "keep" });
    syncComposer();
  }
  updateComposerState();
}

function interruptStream(chat, userMessage, assistantMessage, error) {
  const reason = error?.message || "соединение прервано";

  chat.typewriter?.flush();
  chat.typewriter?.stop();
  chat.typewriter = null;
  chat.streaming = false;
  chat.status = null;
  chat.controller = null;

  userMessage.status = "unconfirmed";
  assistantMessage.status = "error";
  assistantMessage.pending = false;
  assistantMessage.error = `Ответ не подтверждён: ${reason}`;
  chat.lastError = {
    kind: "reconcile",
    message:
      "Соединение прервалось до подтверждения ответа. Обновите историю, чтобы сверить сохранённые сообщения.",
  };

  renderSidebar();
  if (String(state.activeId) === String(chat.id)) {
    renderThread({ anchor: "keep" });
  }
  updateComposerState();
}

async function runStream(chat, content, userMessage, assistantMessage) {
  const controller = new AbortController();
  chat.controller = controller;

  const typewriter = new Typewriter({
    intervalMs: TYPEWRITER_INTERVAL_MS,
    minIntervalMs: TYPEWRITER_MIN_INTERVAL_MS,
    dynamic: OUTPUT.DYNAMIC_SPEED,
    onUpdate: () => {
      assistantMessage.content = typewriter.text;
      paintAssistant(chat, assistantMessage);
    },
    onDrain: () => {
      finalizeCompleted(chat, userMessage, assistantMessage);
    },
  });
  chat.typewriter = typewriter;

  let terminal = false;

  const parser = createSseParser(({ event, data }) => {
    if (terminal) {
      return;
    }

    if (event === SSE_EVENTS.QUEUED || event === SSE_EVENTS.QUEUE_POSITION) {
      const position = Number(data?.position);
      setStatus(
        chat,
        { kind: "queued", position: Number.isFinite(position) ? position : 1 },
        assistantMessage,
      );
      return;
    }

    if (event === SSE_EVENTS.GENERATION_STARTED) {
      setStatus(chat, { kind: "generating" }, assistantMessage);
      return;
    }

    if (event === SSE_EVENTS.DELTA) {
      const text = typeof data?.text === "string" ? data.text : "";
      if (!text) {
        return;
      }
      setStatus(chat, { kind: "generating" }, assistantMessage);
      typewriter.write(text);
      if (activeChat(state) !== chat) {
        typewriter.flush();
      }
      return;
    }

    if (event === SSE_EVENTS.COMPLETED) {
      terminal = true;
      finishStream(chat, userMessage, assistantMessage, data);
      return;
    }

    if (event === SSE_EVENTS.FAILED) {
      terminal = true;
      failStream(chat, userMessage, assistantMessage, data);
    }
  });

  try {
    const body = await api.openMessageStream(chat.id, content, {
      signal: controller.signal,
    });
    const reader = body.getReader();

    for (;;) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      parser.push(value);
    }
    parser.close();

    if (!terminal) {
      interruptStream(chat, userMessage, assistantMessage, null);
    }
  } catch (error) {
    if (error?.name === "AbortError") {
      return;
    }
    if (error instanceof ApiError && error.isUnauthorized) {
      return;
    }
    if (!terminal) {
      interruptStream(chat, userMessage, assistantMessage, error);
    }
  } finally {
    if (chat.controller === controller) {
      chat.controller = null;
    }
  }
}

function activateChat(chatId) {
  const previous = activeChat(state);
  state.activeId = chatId;
  if (previous && previous !== activeChat(state)) {
    previous.typewriter?.flush({ notifyDrain: true });
  }
}

function startNewChat() {
  hideMenu();
  activateChat(DRAFT_CHAT_ID);
  if (state.draft.messages.length > 0) {
    state.draft = createDraftChat();
  }
  state.draft.lastError = null;
  renderSidebar();
  renderThread({ anchor: "bottom" });
  syncComposer();
  closeSidebar();
  if (window.matchMedia("(min-width: 881px)").matches) {
    els.composerInput.focus();
  }
}

function setStatus(chat, status, message) {
  chat.status = status;
  paintAssistant(chat, message);
}

/* Обработчики интерфейса */

function onComposerInput() {
  const chat = activeChat(state);
  if (chat) {
    chat.draft = els.composerInput.value;
  }
  updateComposerState();
  autosizeComposer();
}

function onComposerKeydown(event) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    els.composerForm.requestSubmit();
  }
}

function onThreadClick(event) {
  const action = event.target.closest("[data-action]")?.dataset.action;
  if (action !== "reload-history") {
    return;
  }
  const chat = activeChat(state);
  if (!chat || chat.isDraft) {
    return;
  }
  chat.loaded = false;
  chat.lastError = null;
  void loadHistory(chat, { reconcile: true, force: true });
}

function onSuggestionClick(event) {
  const button = event.target.closest("[data-prompt]");
  if (!button) {
    return;
  }
  const chat = activeChat(state);
  if (!chat) {
    return;
  }
  const prompt = button.dataset.prompt ?? "";
  if (!prompt) {
    return;
  }

  chat.draft = prompt;
  els.composerInput.value = prompt;
  updateComposerState();
  autosizeComposer();

  // Подсказка — это готовый запрос: отправляем его сразу, без второго клика.
  els.composerForm.requestSubmit();
  els.composerInput.focus();
}

function onChatListClick(event) {
  const row = event.target.closest(".chat-row");
  if (!row) {
    return;
  }
  const actionTarget = event.target.closest("[data-action]");
  const action = actionTarget?.dataset.action;

  if (action === "menu") {
    event.stopPropagation();
    openChatMenu(row.dataset.chatId, actionTarget);
    return;
  }
  if (row.classList.contains("is-renaming")) {
    return;
  }
  if (action === "open" || event.target === row) {
    void openChat(row.dataset.chatId);
  }
}

/* Мобильная панель */

function openSidebar() {
  els.sidebar.classList.add("is-open");
  els.scrim.classList.add("is-open");
  els.menuToggle.setAttribute("aria-expanded", "true");
}

function closeSidebar() {
  els.sidebar.classList.remove("is-open");
  els.scrim.classList.remove("is-open");
  els.menuToggle.setAttribute("aria-expanded", "false");
}

/* Запуск приложения */

function wireEvents() {
  els.authForm.addEventListener("submit", (event) => {
    void auth.submit(event);
  });
  els.authSwitch.addEventListener("click", () => auth.toggleMode());
  els.authPasswordToggle?.addEventListener("click", () => auth.togglePasswordVisibility());


  els.logout.addEventListener("click", () => {
    void auth.logout();
  });
  els.newChat.addEventListener("click", startNewChat);

  els.composerForm.addEventListener("submit", onSend);
  els.composerInput.addEventListener("input", onComposerInput);
  els.composerInput.addEventListener("keydown", onComposerKeydown);

  els.chatList.addEventListener("click", onChatListClick);
  els.chatList.addEventListener("dragstart", onDragStart);
  els.chatList.addEventListener("dragover", onDragOver);
  els.chatList.addEventListener("drop", onDrop);
  els.chatList.addEventListener("dragend", onDragEnd);
  els.chatList.addEventListener("dragleave", (event) => {
    if (dragChatId && !els.chatList.contains(event.relatedTarget)) {
      removeDropLine();
    }
  });
  els.chatList.addEventListener("scroll", hideMenu, { passive: true });

  els.messages.addEventListener("click", onThreadClick);
  els.suggestions.addEventListener("click", onSuggestionClick);

  els.thread.addEventListener(
    "scroll",
    () => {
      const chat = activeChat(state);
      if (chat) {
        chat.scrollTop = els.thread.scrollTop;
      }
    },
    { passive: true },
  );

  els.menu.addEventListener("click", (event) => {
    const button = event.target.closest("[data-menu-action]");
    if (button) {
      void onMenuAction(button.dataset.menuAction);
    }
  });

  els.menuToggle.addEventListener("click", () => {
    if (els.sidebar.classList.contains("is-open")) {
      closeSidebar();
    } else {
      openSidebar();
    }
  });
  els.scrim.addEventListener("click", closeSidebar);

  els.trashToggle?.addEventListener("click", () => toggleTrash());
  els.trashClose?.addEventListener("click", () => toggleTrash(false));
  els.trashList?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action='restore']");
    if (button) {
      void restoreTrashChat(button.dataset.chatId);
    }
  });

  document.addEventListener("click", (event) => {
    if (!trash.open) {
      return;
    }
    if (els.trashPanel?.contains(event.target) || els.trashToggle?.contains(event.target)) {
      return;
    }
    toggleTrash(false);
  });

  document.addEventListener("click", (event) => {
    if (els.menu.hidden) {
      return;
    }
    if (els.menu.contains(event.target) || event.target.closest(".chat-row__menu")) {
      return;
    }
    hideMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    if (!els.menu.hidden) {
      hideMenu();
      const trigger = els.chatList.querySelector(".chat-row.is-active .chat-row__menu");
      trigger?.focus({ preventScroll: true });
    } else if (els.sidebar.classList.contains("is-open")) {
      closeSidebar();
    } else if (trash.open) {
      toggleTrash(false);
    }
  });

  window.addEventListener("resize", () => {
    hideMenu();
    if (window.innerWidth > 880) {
      closeSidebar();
    }
  });

  window.addEventListener("beforeunload", abortAllStreams);
}

function init() {
  cacheDom();
  els.menu = document.getElementById("chat-menu");

  const required = ["app", "auth", "authForm", "composerForm", "chatList", "messages", "menu"];
  const missing = required.filter((key) => !els[key]);
  if (missing.length > 0) {
    console.error("Не найдены обязательные элементы интерфейса:", missing);
    return;
  }

  els.scrim.hidden = false;
  wireEvents();
  auth.setMode("login");
  els.app.hidden = true;
  // Форма входа остаётся скрытой, пока не проверена cookie сессии: экран #boot
  // закрывает интерфейс, поэтому окно авторизации не мелькает при перезагрузке.
  els.auth.hidden = true;
  updateComposerState();

  auth.setChecking(true);
  void auth.restore();
}

init();
