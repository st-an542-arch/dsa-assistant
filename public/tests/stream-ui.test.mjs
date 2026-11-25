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
window.confirm = () => true;

globalThis.window = window;
globalThis.document = window.document;
globalThis.Event = window.Event;
globalThis.MouseEvent = window.MouseEvent;
globalThis.KeyboardEvent = window.KeyboardEvent;
globalThis.HTMLElement = window.HTMLElement;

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
const parts = ["Потоковый ", "ответ ", "готов."];
const calls = [];
const chats = [];
let nextChatId = 50;
let nextMessageId = 100;
const json = (payload, status = 200) => new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });

function sseResponse(chatId, content) {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      const send = (event, data) => controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      send("generation_started", {});
      for (const part of parts) {
        await delay(100);
        send("delta", { text: part });
      }
      send("completed", {
        user_message: { id: (nextMessageId += 1), chat_id: chatId, role: "user", content, created_at: "2026-01-01T00:00:01Z", metadata: {} },
        assistant_message: { id: (nextMessageId += 1), chat_id: chatId, role: "assistant", content: ANSWER, created_at: "2026-01-01T00:00:02Z", metadata: {} },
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
    const chat = { id: (nextChatId += 1), title: body.title, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" };
    chats.unshift(chat);
    return json(chat, 201);
  }
  if (/\/messages$/.test(pathname)) {
    return json([]);
  }
  if (/\/messages\/stream$/.test(pathname)) {
    return sseResponse(Number(pathname.split("/")[3]), body.content);
  }
  return json({ code: "not_found", message: pathname, details: [] }, 404);
};

test("потоковый вывод: символы появляются постепенно и не теряются при переключении", async () => {
  await import(pathToFileURL(path.join(site, "js/app.js")).href);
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

  click($("#new-chat"));
  await delay(10);
  const chatId = String(chats[0].id);
  click($(`.chat-row[data-chat-id="${chatId}"] .chat-row__main`));

  await waitFor(() => $("#messages").textContent.includes(ANSWER), "полный ответ после возврата");
  assert.equal(document.querySelectorAll("#messages .msg--assistant").length, 1);
  assert.equal($("#composer-input").value, "");
  assert.ok($("#messages").textContent.includes(prompt));

  window.close();
});