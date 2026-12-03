/**
 * Преобразование DTO backend (snake_case) в состояние интерфейса (camelCase).
 *
 * Все обращения к полям вида `user_name`, `created_at`, `chat_id` собраны
 * здесь, чтобы остальной код не зависел от формата провода.
 */

export function userFromApi(raw) {
  if (!raw) {
    return null;
  }
  return {
    id: raw.id,
    login: raw.login,
    userName: raw.user_name,
    createdAt: raw.created_at ?? null,
  };
}

export function chatFromApi(raw) {
  return {
    id: raw.id,
    title: raw.title,
    createdAt: raw.created_at ?? null,
    updatedAt: raw.updated_at ?? null,
  };
}

export function messageFromApi(raw) {
  return {
    id: raw.id,
    chatId: raw.chat_id,
    role: raw.role,
    content: raw.content ?? "",
    createdAt: raw.created_at,
    metadata: raw.metadata ?? {},
  };
}

export function authPayload({ login, userName, password }) {
  return { login, user_name: userName, password };
}

export function completedFromEvent(data) {
  return {
    userMessage: data?.user_message ? messageFromApi(data.user_message) : null,
    assistantMessage: data?.assistant_message ? messageFromApi(data.assistant_message) : null,
  };
}