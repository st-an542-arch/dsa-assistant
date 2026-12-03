import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath, pathToFileURL } from "node:url";
import { JSDOM } from "jsdom";

const here = path.dirname(fileURLToPath(import.meta.url));
const site = path.resolve(here, "..", "site");
const html = fs.readFileSync(path.join(site, "index.html"), "utf8");

const dom = new JSDOM(html, { url: "http://localhost:8000/", pretendToBeVisual: true });
const { window } = dom;
window.matchMedia = () => ({
  matches: true,
  media: "",
  addEventListener() {},
  removeEventListener() {},
  addListener() {},
  removeListener() {},
  dispatchEvent() { return false; },
});
let confirmCalls = 0;
window.confirm = () => {
  confirmCalls += 1;
  return true;
};

globalThis.window = window;
globalThis.document = window.document;
globalThis.Event = window.Event;
globalThis.MouseEvent = window.MouseEvent;
globalThis.KeyboardEvent = window.KeyboardEvent;
globalThis.HTMLElement = window.HTMLElement;
Object.defineProperty(globalThis, "navigator", {
  configurable: true,
  value: window.navigator,
});

const $ = (selector) => document.querySelector(selector);
const click = (element) => element.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));

async function waitFor(predicate, label) {
  const started = Date.now();
  while (Date.now() - started < 6000) {
    if (predicate()) return;
    await delay(15);
  }
  throw new Error(`Таймаут: ${label}`);
}

const ANSWER = "Потоковый ответ готов.";
const SECOND_ANSWER = "Ответ второго чата.\n\n```python\nprint(42)\n```";
const parts = ["Потоковый ", "ответ ", "готов."];
const calls = [];
const chats = [];
let nextChatId = 50;
let nextMessageId = 100;
const finishFirst = Promise.withResolvers();
const createSecond = Promise.withResolvers();
const deletedChats = new Map();
let clipboardText = "";
Object.defineProperty(window.navigator, "clipboard", {
  configurable: true,
  value: {
    async writeText(value) {
      clipboardText = value;
    },
  },
});
const json = (payload, status = 200) => new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });

function sseResponse(chatId, content, signal) {
  const encoder = new TextEncoder();
  const first = chatId === 51;
  const answer = first ? ANSWER : SECOND_ANSWER;
  const stream = new ReadableStream({
    async start(controller) {
      const send = (event, data) => controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      send("generation_started", {});
      for (const part of first ? parts : ["Ответ второго ", "чата.\n\n```python\nprint(42)\n```"]) {
        await delay(100);
        send("delta", { text: part });
      }
      if (first) await finishFirst.promise;
      if (signal.aborted) {
        controller.error(signal.reason);
        return;
      }
      send("completed", {
        user_message: { id: (nextMessageId += 1), chat_id: chatId, role: "user", content, created_at: "2026-01-01T00:00:01Z", metadata: {} },
        assistant_message: { id: (nextMessageId += 1), chat_id: chatId, role: "assistant", content: answer, created_at: "2026-01-01T00:00:02Z", metadata: {} },
      });
      controller.close();
    },
  });
  return new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

globalThis.fetch = async (url, options = {}) => {
  const pathname = new URL(String(url), "http://localhost:8000").pathname;
  const method = String(options.method || "GET").toUpperCase();
  const body = options.body ? JSON.parse(options.body) : undefined;
  calls.push({ pathname, method, body });

  if (pathname === "/api/users/me") {
    return json({ id: 1, login: "stream_user", user_name: "Поток", created_at: "2026-01-01T00:00:00Z" });
  }
  if (pathname === "/api/chats" && method === "GET") {
    return json(chats);
  }
  if (pathname === "/api/chats" && method === "POST") {
    if (nextChatId === 51) await createSecond.promise;
    const chat = { id: (nextChatId += 1), title: body.title, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" };
    chats.unshift(chat);
    return json(chat, 201);
  }
  if (pathname === "/api/chats/trash" && method === "GET") {
    return json([...deletedChats.values()].map((chat) => ({ ...chat, deleted_at: "2026-01-01T00:00:03Z" })));
  }
  if (/^\/api\/chats\/\d+\/restore$/.test(pathname) && method === "POST") {
    const chatId = Number(pathname.split("/")[3]);
    const restored = deletedChats.get(chatId);
    if (!restored) return json({ code: "not_found" }, 404);
    deletedChats.delete(chatId);
    return json(restored);
  }
  if (/^\/api\/chats\/\d+$/.test(pathname) && method === "DELETE") {
    const chatId = Number(pathname.split("/")[3]);
    const chat = chats.find((item) => item.id === chatId);
    if (chat) deletedChats.set(chatId, chat);
    return new Response(null, { status: 204 });
  }
  if (/\/messages$/.test(pathname)) {
    return json([]);
  }
  if (/\/messages\/stream$/.test(pathname)) {
    return sseResponse(Number(pathname.split("/")[3]), body.content, options.signal);
  }
  return json({ code: "not_found", message: pathname, details: [] }, 404);
};

test("два одновременных потока: переключение чатов не прерывает ответы", async (t) => {
  t.after(() => window.close());
  await import(pathToFileURL(path.join(site, "static/js/app.js")).href);
  await waitFor(() => !$("#app").hidden, "вход по cookie");

  const suggestion = $("#suggestions [data-prompt]");
  const prompt = suggestion.dataset.prompt;
  click(suggestion);

  await waitFor(() => {
    const node = $("#messages .msg--assistant .msg__content");
    return Boolean(node && node.textContent.length > 0);
  }, "первый символ ответа");

  const lengths = [];
  for (let index = 0; index < 8; index += 1) {
    const node = $("#messages .msg--assistant .msg__content");
    if (!node) {
      break;
    }
    lengths.push(node.textContent.length);
    await delay(20);
  }
  const distinct = new Set(lengths.filter((value) => value > 0));
  assert.ok(distinct.size >= 2, `длины не растут: ${lengths.join(",")}`);

  const chatId = String(chats[0].id);
  const chatButton = (id) => $(`.chat-row[data-chat-id="${id}"] .chat-row__main`);
  click($("#new-chat"));
  const secondPrompt = "Вопрос второго чата";
  $("#composer-input").value = secondPrompt;
  $("#composer-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
  click(chatButton(chatId));
  createSecond.resolve();

  await waitFor(() => calls.some(({ pathname }) => pathname === "/api/chats/52/messages/stream"), "запрос второго чата");
  assert.equal($(".chat-row.is-active").dataset.chatId, chatId);
  assert.ok($("#messages").textContent.includes(prompt));

  click(chatButton("52"));
  finishFirst.resolve();
  await waitFor(() => !$(`.chat-row[data-chat-id="${chatId}"] .chat-row__badge`), "первый ответ завершился в фоне");
  await waitFor(() => $("#messages").textContent.includes("print(42)"), "ответ второго чата");
  assert.ok($("#messages").textContent.includes(secondPrompt));
  await waitFor(() => $("#messages .code-copy"), "кнопка копирования кода");
  const copyButton = $("#messages .code-copy");
  click(copyButton);
  await waitFor(() => clipboardText === "print(42)", "код скопирован");

  click(chatButton(chatId));

  await waitFor(() => $("#messages").textContent.includes(ANSWER), "полный ответ после возврата");
  assert.equal(document.querySelectorAll("#messages .msg--assistant").length, 1);
  assert.equal($("#composer-input").value, "");
  assert.ok($("#messages").textContent.includes(prompt));

  click($(`.chat-row[data-chat-id="${chatId}"] .chat-row__menu`));
  click($('[data-menu-action="delete"]'));
  await waitFor(() => !chatButton(chatId), "диалог удалён без подтверждения");
  assert.equal(confirmCalls, 0);
  const restore = $("#toast .toast__action");
  assert.ok(restore, "нет кнопки восстановления");
  assert.equal($("#trash-count").textContent, "1");
  click($("#trash-toggle"));
  await waitFor(() => $("#trash-panel").hidden === false, "корзина открыта");
  assert.ok($("#trash-panel").textContent.includes("Вернуть"));

  click($(`.trash-item[data-chat-id="${chatId}"] .trash-item__restore`));
  await waitFor(() => chatButton(chatId), "диалог восстановлен");
  assert.ok($("#toast").textContent.includes("восстановлен"));

});