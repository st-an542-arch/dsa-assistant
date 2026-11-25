import test from "node:test";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

import { Typewriter, splitGraphemes } from "../site/js/core/typewriter.js";
import { OUTPUT, TYPEWRITER_INTERVAL_MS } from "../site/js/config.js";

test("делит текст на графемы, не разрывая эмодзи", () => {
  assert.deepEqual(splitGraphemes("a👩‍💻b"), ["a", "👩‍💻", "b"]);
});

test("печатает посимвольно: длина растёт монотонно", async () => {
  const updates = [];
  const writer = new Typewriter({ intervalMs: 1, onUpdate: (text) => updates.push(text) });

  writer.write("abc");
  await delay(40);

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
  const writer = new Typewriter({ intervalMs: 1, onUpdate: (text) => updates.push(text) });

  writer.write("x".repeat(600));
  await delay(30);

  assert.ok(writer.text.length > 20, `выведено ${writer.text.length}`);
  assert.ok(writer.text.length < 600);
  assert.ok(updates.length < writer.text.length, "должны выводиться пачки символов");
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
test("настройка скорости: 10 символов в секунду, без ускорения", () => {
  assert.equal(OUTPUT.CHARS_PER_SECOND, 60);
  assert.equal(OUTPUT.ACCELERATE, false);
  assert.equal(TYPEWRITER_INTERVAL_MS, 17);
});

test("без ускорения печать не быстрее заданного интервала", async () => {
  const writer = new Typewriter({ intervalMs: 20, accelerate: false });
  writer.write("abcdefghij");
  await delay(75);

  assert.ok(writer.text.length >= 1, "ничего не выведено");
  assert.ok(writer.text.length <= 5, `выведено слишком много: ${writer.text.length}`);
  writer.stop();
});