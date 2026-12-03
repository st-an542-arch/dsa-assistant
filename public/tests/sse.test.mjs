import test from "node:test";
import assert from "node:assert/strict";

import { createSseParser } from "../site/static/js/core/sse.js";

const PAYLOAD =
  'event: queued\ndata: {"position": 2}\n\n' +
  'event: delta\ndata: {"text": "При"}\n\n' +
  'event: delta\ndata: {"text": "вет 👋"}\n\n';

function parse(chunks) {
  const events = [];
  const parser = createSseParser((event) => events.push(event));
  for (const chunk of chunks) {
    parser.push(chunk);
  }
  parser.close();
  return events;
}

test("собирает события из произвольных сетевых фрагментов", () => {
  for (const size of [1, 2, 3, 5, 7, 11, 17]) {
    const chunks = [];
    for (let index = 0; index < PAYLOAD.length; index += size) {
      chunks.push(PAYLOAD.slice(index, index + size));
    }

    const events = parse(chunks);

    assert.equal(events.length, 3, `size=${size}`);
    assert.equal(events[0].event, "queued");
    assert.deepEqual(events[0].data, { position: 2 });
    assert.equal(events[1].data.text, "При");
    assert.equal(events[2].data.text, "вет 👋");
  }
});

test("поддерживает CRLF и комментарии", () => {
  const events = parse([': ping\r\n\r\nevent: completed\r\ndata: {"ok":true}\r\n\r\n']);

  assert.equal(events.length, 1);
  assert.equal(events[0].event, "completed");
  assert.deepEqual(events[0].data, { ok: true });
});

test("не ломает UTF-8 на границе байтов", () => {
  const bytes = new TextEncoder().encode('event: delta\ndata: {"text":"привет 👋"}\n\n');
  const events = parse(Array.from(bytes, (byte) => new Uint8Array([byte])));

  assert.equal(events.length, 1);
  assert.equal(events[0].data.text, "привет 👋");
});

test("отдаёт последнее событие без завершающей пустой строки", () => {
  const events = parse(['event: completed\ndata: {"ok":true}']);

  assert.equal(events.length, 1);
  assert.equal(events[0].event, "completed");
});

test("склеивает несколько data-строк", () => {
  const events = parse(["data: line1\ndata: line2\n\n"]);

  assert.equal(events.length, 1);
  assert.equal(events[0].data, "line1\nline2");
});

test("игнорирует кадры без data", () => {
  assert.deepEqual(parse(["event: ping\n\n: comment\n\n"]), []);
});