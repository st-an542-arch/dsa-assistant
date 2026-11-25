/**
 * Порядок диалогов в левой колонке.
 *
 * Серверный API не поддерживает произвольную сортировку, поэтому порядок
 * хранится в localStorage отдельно для каждого пользователя.
 */

const ORDER_PREFIX = "dsa-assistant:chat-order:";

/** Создаёт хранилище порядка диалогов для конкретного пользователя. */
export function createOrderStore(storage, userId) {
  const key = `${ORDER_PREFIX}${userId}`;

  return {
    key,
    load() {
      if (!storage) {
        return null;
      }
      try {
        const raw = storage.getItem(key);
        if (!raw) {
          return null;
        }
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) {
          return null;
        }
        return parsed.map((value) => String(value)).filter(Boolean);
      } catch {
        return null;
      }
    },
    save(ids) {
      if (!storage) {
        return;
      }
      try {
        storage.setItem(key, JSON.stringify(ids.map((value) => String(value))));
      } catch {
        /* Хранилище может быть недоступно (приватный режим, запрет cookies). */
      }
    },
    clear() {
      if (!storage) {
        return;
      }
      try {
        storage.removeItem(key);
      } catch {
        /* Игнорируем недоступное хранилище. */
      }
    },
  };
}

/** Объединяет сохранённый порядок с актуальным списком диалогов сервера. */
export function mergeOrder(saved, currentIds) {
  const current = Array.from(currentIds, (value) => String(value));
  const known = new Set(current);
  const result = [];

  for (const id of Array.isArray(saved) ? saved : []) {
    const value = String(id);
    if (known.has(value) && !result.includes(value)) {
      result.push(value);
    }
  }
  for (const id of current) {
    if (!result.includes(id)) {
      result.push(id);
    }
  }
  return result;
}

/** Перемещает диалог на позицию targetIndex в массиве без него. */
export function moveChat(ids, chatId, targetIndex) {
  const value = String(chatId);
  const rest = Array.from(ids, (id) => String(id)).filter((id) => id !== value);
  const index = Math.max(0, Math.min(Number(targetIndex) || 0, rest.length));
  return [...rest.slice(0, index), value, ...rest.slice(index)];
}