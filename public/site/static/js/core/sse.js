/**
 * Разбор Server-Sent Events без зависимости от DOM.
 */

function parseBlock(block) {
  let eventName = "message";
  const dataLines = [];

  for (const line of block.split(/\r?\n/)) {
    if (!line || line.startsWith(":")) {
      continue;
    }
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) {
      value = value.slice(1);
    }
    if (field === "event") {
      eventName = value.trim();
    } else if (field === "data") {
      dataLines.push(value);
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  const raw = dataLines.join("\n");
  let data = raw;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }
  }
  return { event: eventName, data };
}

/** Создаёт потоковый парсер SSE: сетевые фрагменты могут быть любыми. */
export function createSseParser(onEvent) {
  let buffer = "";
  const decoder = new TextDecoder("utf-8");

  const drain = () => {
    let match = /\r?\n\r?\n/.exec(buffer);
    while (match) {
      const block = buffer.slice(0, match.index);
      buffer = buffer.slice(match.index + match[0].length);
      if (block.trim()) {
        const parsed = parseBlock(block);
        if (parsed) {
          onEvent(parsed);
        }
      }
      match = /\r?\n\r?\n/.exec(buffer);
    }
  };

  return {
    push(chunk) {
      buffer += typeof chunk === "string" ? chunk : decoder.decode(chunk, { stream: true });
      drain();
    },
    close() {
      buffer += decoder.decode();
      drain();
      if (buffer.trim()) {
        const parsed = parseBlock(buffer);
        buffer = "";
        if (parsed) {
          onEvent(parsed);
        }
      }
    },
  };
}