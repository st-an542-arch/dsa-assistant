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
  matches: false,
  media: "",
  addEventListener() {},
  removeEventListener() {},
  addListener() {},
  removeListener() {},
  dispatchEvent() { return false; },
});

globalThis.window = window;
globalThis.document = window.document;
globalThis.Event = window.Event;
globalThis.MouseEvent = window.MouseEvent;
globalThis.KeyboardEvent = window.KeyboardEvent;
globalThis.HTMLElement = window.HTMLElement;

const $ = (selector) => document.querySelector(selector);
const click = (element) => element.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
const json = (payload, status = 200) => new Response(JSON.stringify(payload), {
  status,
  headers: { "Content-Type": "application/json" },
});

async function waitFor(predicate, label) {
  const started = Date.now();
  while (Date.now() - started < 6000) {
    if (predicate()) return;
    await delay(15);
  }
  throw new Error(`Таймаут: ${label}`);
}

let releaseProfile = null;

globalThis.fetch = async (url) => {
  const pathname = new URL(String(url), "http://localhost:8000").pathname;
  if (pathname === "/api/users/me") {
    return new Promise((resolve) => {
      releaseProfile = () => resolve(json({ code: "authentication_failed", message: "Требуется вход.", details: [] }, 401));
    });
  }
  if (pathname === "/api/chats") {
    return json([]);
  }
  return json({ code: "not_found", message: pathname, details: [] }, 404);
};

test("при перезагрузке форма входа не мелькает, пароль можно показать", async () => {
  // Разметка отдаётся браузеру уже с экраном загрузки и скрытой формой.
  assert.equal($("#boot").hidden, false, "экран загрузки должен быть виден до JS");
  assert.equal($("#auth").hidden, true, "форма входа не должна быть видна до проверки сессии");

  await import(pathToFileURL(path.join(site, "static/js/app.js")).href);

  await waitFor(() => Boolean(releaseProfile), "запрос профиля при восстановлении");
  assert.equal($("#boot").hidden, false, "экран загрузки виден во время проверки cookie");
  assert.equal($("#auth").hidden, true, "форма входа не видна во время проверки cookie");

  releaseProfile();
  await waitFor(() => !$("#auth").hidden, "показ формы после 401");
  assert.equal($("#boot").hidden, true, "экран загрузки скрыт после проверки");
  assert.equal($("#app").hidden, true, "приложение остаётся скрытым без сессии");

  const password = $("#auth-password");
  const toggle = $("#auth-password-toggle");
  assert.equal(password.type, "password");
  assert.equal(toggle.getAttribute("aria-pressed"), "false");

  click(toggle);
  assert.equal(password.type, "text", "пароль показывается");
  assert.equal(toggle.getAttribute("aria-pressed"), "true");
  assert.equal(toggle.getAttribute("aria-label"), "Скрыть пароль");

  click(toggle);
  assert.equal(password.type, "password", "пароль снова скрывается");
  assert.equal(toggle.getAttribute("aria-pressed"), "false");

  // В режиме регистрации тот же переключатель и пароль снова скрыт.
  click(toggle);
  click($("#auth-switch"));
  assert.equal(password.type, "password");
  assert.equal(toggle.getAttribute("aria-pressed"), "false");
  assert.equal($("#auth-title").textContent, "Регистрация");

  window.close();
});
