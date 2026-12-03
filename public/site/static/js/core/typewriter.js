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

/**
 * Интервал до следующего кадра при адаптивной печати.
 *
 * Чем больше символов ждёт в очереди, тем короче пауза. Значение сглаживается,
 * чтобы скорость не «дёргалась», и ограничивается minMs/maxMs.
 */
export function adaptiveIntervalMs(currentMs, backlog, { baseCps, minMs, maxMs }) {
  if (backlog <= 0) {
    return maxMs;
  }
  const desiredCps = Math.min(baseCps + backlog * 3, 1000 / minMs);
  const desiredMs = 1000 / desiredCps;
  const smoothed = currentMs * 0.55 + desiredMs * 0.45;
  return Math.min(Math.max(smoothed, minMs), maxMs);
}

/** Печатает текст по одному видимому символу с адаптивной скоростью. */
export class Typewriter {
  constructor({
    onUpdate = () => {},
    onDrain = () => {},
    intervalMs = 16,
    baseIntervalMs,
    minIntervalMs = 4,
    maxIntervalMs,
    dynamic = false,
    accelerate = false,
  } = {}) {
    this._onUpdate = onUpdate;
    this._onDrain = onDrain;

    const base = Math.max(0, baseIntervalMs ?? intervalMs);
    this._baseInterval = base;
    this._minInterval = Math.min(Math.max(0, minIntervalMs), base);
    this._maxInterval = Math.max(base, maxIntervalMs ?? base);
    // accelerate оставлен для обратной совместимости с прежним API.
    this._dynamic = Boolean(dynamic || accelerate);
    this._currentInterval = this._maxInterval;
    this._baseCps = base > 0 ? 1000 / base : 0;
    // С этого отставания печать идёт пачками, чтобы не растягивать ответ.
    this._batchThreshold = Math.max(32, Math.round(this._baseCps * 2));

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

  /** Текущий интервал печати в миллисекундах (меняется при адаптации). */
  get intervalMs() {
    return this._currentInterval;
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
    this._timer = setTimeout(() => this._tick(), this._currentInterval);
  }

  _resetSpeed() {
    this._currentInterval = this._maxInterval;
  }

  _tick() {
    this._timer = null;
    if (this._closed) {
      return;
    }
    const backlog = this._queue.length;
    if (backlog === 0) {
      this._resetSpeed();
      this._onDrain();
      return;
    }

    if (this._dynamic) {
      this._currentInterval = adaptiveIntervalMs(this._currentInterval, backlog, {
        baseCps: this._baseCps,
        minMs: this._minInterval,
        maxMs: this._maxInterval,
      });
    }

    let batch = 1;
    if (this._dynamic && backlog > this._batchThreshold) {
      batch = Math.min(16, Math.ceil(backlog / this._batchThreshold));
    }

    for (let index = 0; index < batch && this._queue.length > 0; index += 1) {
      this._visible.push(this._queue.shift());
    }
    this._onUpdate(this.text);

    if (this._queue.length > 0) {
      this._schedule();
    } else {
      this._resetSpeed();
      this._onDrain();
    }
  }

  /** Мгновенно показывает весь полученный текст. */
  flush({ notifyDrain = false } = {}) {
    if (this._queue.length === 0) {
      return;
    }
    this._visible.push(...this._queue);
    this._queue = [];
    this._resetSpeed();
    this._onUpdate(this.text);
    if (notifyDrain) {
      this._onDrain();
    }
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