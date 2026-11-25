/**
 * Посимвольный вывод текста (графемы, адаптивная скорость).
 */

const GRAPHEME_SEGMENTER =
  typeof Intl !== "undefined" && typeof Intl.Segmenter === "function"
    ? new Intl.Segmenter("ru", { granularity: "grapheme" })
    : null;

/** Делит строку на видимые символы, не разрывая эмодзи и составные знаки. */
export function splitGraphemes(text) {
  if (!text) {
    return [];
  }
  if (GRAPHEME_SEGMENTER) {
    return Array.from(GRAPHEME_SEGMENTER.segment(String(text)), (part) => part.segment);
  }
  return Array.from(String(text));
}

/** Печатает текст по одному видимому символу с ускорением при отставании. */
export class Typewriter {
  constructor({ onUpdate = () => {}, onDrain = () => {}, intervalMs = 16, accelerate = true } = {}) {
    this._onUpdate = onUpdate;
    this._onDrain = onDrain;
    this._interval = Math.max(0, intervalMs);
    this._accelerate = Boolean(accelerate);
    this._queue = [];
    this._visible = [];
    this._timer = null;
    this._closed = false;
  }

  get text() {
    return this._visible.join("");
  }

  get isIdle() {
    return this._queue.length === 0;
  }

  write(text) {
    if (this._closed || !text) {
      return;
    }
    for (const char of splitGraphemes(text)) {
      this._queue.push(char);
    }
    this._schedule();
  }

  _schedule() {
    if (this._timer !== null || this._closed || this._queue.length === 0) {
      return;
    }
    this._timer = setTimeout(() => this._tick(), this._interval);
  }

  _tick() {
    this._timer = null;
    if (this._closed) {
      return;
    }
    const backlog = this._queue.length;
    if (backlog === 0) {
      this._onDrain();
      return;
    }

    let batch = 1;
    if (this._accelerate) {
      if (backlog > 400) {
        batch = Math.ceil(backlog / 40);
      } else if (backlog > 80) {
        batch = 3;
      }
    }

    for (let index = 0; index < batch && this._queue.length > 0; index += 1) {
      this._visible.push(this._queue.shift());
    }
    this._onUpdate(this.text);

    if (this._queue.length > 0) {
      this._schedule();
    } else {
      this._onDrain();
    }
  }

  /** Мгновенно показывает весь полученный текст. */
  flush() {
    if (this._queue.length === 0) {
      return;
    }
    this._visible.push(...this._queue);
    this._queue = [];
    this._onUpdate(this.text);
  }

  /** Останавливает вывод; уже показанный текст сохраняется. */
  stop() {
    this._closed = true;
    if (this._timer !== null) {
      clearTimeout(this._timer);
      this._timer = null;
    }
  }
}