import test from "node:test";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

import { Typewriter, adaptiveIntervalMs, splitGraphemes } from "../site/static/js/core/typewriter.js";
import { OUTPUT, TYPEWRITER_INTERVAL_MS, TYPEWRITER_MIN_INTERVAL_MS } from "../site/static/js/config.js";

test("делит текст на графемы, не разрывая эмодзи", () => {
  assert.deepEqual(splitGraphemes("a👩‍💻b"), ["a", "👩‍💻", "b"]);
});

test("адаптивный интервал сокращается при росте очереди", () => {
  const options = { baseCps: 40, minMs: 4, maxMs: 25 };

  assert.equal(adaptiveIntervalMs(25, 0, options), 25);
  const small = adaptiveIntervalMs(25, 10, options);
  const medium = adaptiveIntervalMs(small, 50, options);
  const huge = adaptiveIntervalMs(medium, 1000, options);
  let converged = huge;
  for (let step = 0; step < 40; step += 1) {
    converged = adaptiveIntervalMs(converged, 1000, options);
  }

  assert.ok(small < 25, `small=${small}`);
  assert.ok(medium <= small, `medium=${medium}`);
  assert.ok(huge < medium, `huge=${huge}`);
  assert.ok(converged < 5, `converged=${converged}`);
});

test("печатает посимвольно: длина растёт монотонно", async () => {
  const updates = [];
  const writer = new Typewriter({ intervalMs: 1, onUpdate: (text) => updates.push(text) });

  writer.write("abc");
  const deadline = Date.now() + 2000;
  while (writer.text !== "abc" && Date.now() < deadline) {
    await delay(10);
  }

  assert.equal(writer.text, "abc");
  assert.ok(updates.length >= 2, `кадров: ${updates.length}`);
  for (let index = 1; index < updates.length; index += 1) {
    assert.ok(updates[index].startsWith(updates[index - 1]));
    assert.ok(updates[index].length > updates[index - 1].length);
  }
  writer.stop();
});

test("ускоряется при большом отставании", async () => {
  const updates = [];
  const writer = new Typewriter({
    intervalMs: 25,
    minIntervalMs: 2,
    dynamic: true,
    onUpdate: (text) => updates.push(text),
  });

  writer.write("x".repeat(600));
  await delay(120);

  assert.ok(writer.text.length > 20, `выведено ${writer.text.length}`);
  assert.ok(writer.text.length < 600);
  assert.ok(updates.length < writer.text.length, "должны выводиться пачки символов");
  assert.ok(writer.intervalMs < 25, `интервал не уменьшился: ${writer.intervalMs}`);
  writer.stop();
});

test("flush показывает весь полученный текст сразу", () => {
  const updates = [];
  const writer = new Typewriter({ intervalMs: 50, onUpdate: (text) => updates.push(text) });

  writer.write("abcdef");
  writer.flush();

  assert.equal(writer.text, "abcdef");
  assert.equal(updates.at(-1), "abcdef");
  writer.stop();
});

test("stop останавливает вывод и не теряет уже показанное", async () => {
  const writer = new Typewriter({ intervalMs: 1 });
  writer.write("abcdef");
  await delay(5);
  const shown = writer.text;

  writer.stop();
  await delay(20);

  assert.equal(writer.text, shown);
  assert.notEqual(writer.text, "abcdef");
});
test("настройка скорости: базовая 40 символов в секунду, ускорение до 250", () => {
  assert.equal(OUTPUT.CHARS_PER_SECOND, 40);
  assert.equal(OUTPUT.DYNAMIC_SPEED, true);
  assert.equal(OUTPUT.MAX_CHARS_PER_SECOND, 250);
  assert.equal(TYPEWRITER_INTERVAL_MS, 25);
  assert.equal(TYPEWRITER_MIN_INTERVAL_MS, 4);
});

test("без динамики печать не быстрее базового интервала", async () => {
  const writer = new Typewriter({ intervalMs: 25, dynamic: false });
  writer.write("abcdefghij");
  await delay(80);

  assert.ok(writer.text.length >= 1, "ничего не выведено");
  assert.ok(writer.text.length <= 4, `выведено слишком много: ${writer.text.length}`);
  writer.stop();
});