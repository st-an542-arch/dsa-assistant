import test from "node:test";
import assert from "node:assert/strict";

import { authPayload, chatFromApi, completedFromEvent, messageFromApi, userFromApi } from "../site/static/js/dto.js";
import { CONTRACTS, DEFAULT_CHAT_TITLE, ENDPOINTS, LIMITS, SSE_EVENTS } from "../site/static/js/contracts.js";
import { OUTPUT, TYPEWRITER_INTERVAL_MS, TYPEWRITER_MIN_INTERVAL_MS } from "../site/static/js/config.js";

test("DTO backend преобразуются в camelCase", () => {
  assert.deepEqual(userFromApi({ id: 7, login: "ivan", user_name: "Иван", created_at: "2026-01-01T00:00:00Z" }), {
    id: 7,
    login: "ivan",
    userName: "Иван",
    createdAt: "2026-01-01T00:00:00Z",
  });
  assert.deepEqual(chatFromApi({ id: 3, title: "Тема", created_at: "a", updated_at: "b" }), {
    id: 3,
    title: "Тема",
    createdAt: "a",
    updatedAt: "b",
  });
  assert.deepEqual(messageFromApi({ id: 5, chat_id: 3, role: "user", content: "вопрос", created_at: "t", metadata: {} }), {
    id: 5,
    chatId: 3,
    role: "user",
    content: "вопрос",
    createdAt: "t",
    metadata: {},
  });
});

test("authPayload отправляет snake_case backend", () => {
  assert.deepEqual(authPayload({ login: "ivan", userName: "Иван", password: "secret" }), {
    login: "ivan",
    user_name: "Иван",
    password: "secret",
  });
});

test("completedFromEvent разбирает оба сообщения", () => {
  const completed = completedFromEvent({
    user_message: { id: 1, chat_id: 2, role: "user", content: "q", created_at: "a", metadata: {} },
    assistant_message: { id: 2, chat_id: 2, role: "assistant", content: "a", created_at: "b", metadata: {} },
  });

  assert.equal(completed.userMessage.id, 1);
  assert.equal(completed.userMessage.chatId, 2);
  assert.equal(completed.assistantMessage.content, "a");
  assert.equal(completedFromEvent({}).assistantMessage, null);
});

test("endpoints собираются из шаблонов backend", () => {
  assert.equal(ENDPOINTS.login, "/auth/login");
  assert.equal(ENDPOINTS.chat(15), "/chats/15");
  assert.equal(ENDPOINTS.messages(15, "?limit=100&offset=0"), "/chats/15/messages?limit=100&offset=0");
  assert.equal(ENDPOINTS.stream(15), "/chats/15/messages/stream");
});

test("контракты содержат значения backend", () => {
  assert.equal(DEFAULT_CHAT_TITLE, "Новый диалог");
  assert.equal(CONTRACTS.defaultChatTitle, DEFAULT_CHAT_TITLE);
  assert.equal(LIMITS.MESSAGE_MAX, 8000);
  assert.equal(LIMITS.MESSAGE_PAGE_SIZE, 100);
  assert.deepEqual(Object.values(SSE_EVENTS), [
    "queued",
    "queue_position",
    "generation_started",
    "delta",
    "completed",
    "failed",
  ]);
});
test("скорость вывода задана динамической", () => {
  assert.equal(OUTPUT.CHARS_PER_SECOND, 40);
  assert.equal(OUTPUT.DYNAMIC_SPEED, true);
  assert.equal(OUTPUT.MAX_CHARS_PER_SECOND, 250);
  assert.equal(TYPEWRITER_INTERVAL_MS, 25);
  assert.equal(TYPEWRITER_MIN_INTERVAL_MS, 4);
});