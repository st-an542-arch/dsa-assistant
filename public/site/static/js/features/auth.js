/**
 * Авторизация и сессия: вход, регистрация, восстановление, выход.
 *
 * Соответствует interfaces/api/routers/auth.py и application/user.
 * Сессия хранится в HttpOnly-cookie, поэтому токен здесь не обрабатывается.
 */

import { ApiError } from "../core/http.js";
import { ERROR_CODES, LIMITS, LOGIN_PATTERN } from "../contracts.js";

export function createAuthFeature({ api, els, enterApp, resetSession, showToast }) {
  let mode = "login";
  let busy = false;
  let checking = true;
  let closing = false;

  function setMode(next) {
    mode = next === "register" ? "register" : "login";
    const isRegister = mode === "register";

    els.authTitle.textContent = isRegister ? "Регистрация" : "Вход в аккаунт";
    els.authSubmit.textContent = isRegister ? "Зарегистрироваться" : "Войти";
    els.authSwitchText.textContent = isRegister ? "Уже есть аккаунт?" : "Нет аккаунта?";
    els.authSwitch.textContent = isRegister ? "Войти" : "Создать аккаунт";
    els.authPassword.autocomplete = isRegister ? "new-password" : "current-password";

    els.authUserNameField.hidden = !isRegister;
    els.authUserName.required = isRegister;
    els.authLoginHint.hidden = !isRegister;

    // Пароль всегда снова скрыт: после выхода и при смене режима.
    setPasswordVisible(false);
    setError("");
  }

  function setError(message) {
    els.authError.textContent = message ?? "";
    els.authError.hidden = !message;
  }

  /** Показ пароля: type=password ↔ type=text, состояние кнопки для скринридеров. */
  function setPasswordVisible(visible) {
    const show = Boolean(visible);
    els.authPassword.type = show ? "text" : "password";
    if (!els.authPasswordToggle) {
      return;
    }
    const label = show ? "Скрыть пароль" : "Показать пароль";
    els.authPasswordToggle.setAttribute("aria-pressed", String(show));
    els.authPasswordToggle.setAttribute("aria-label", label);
    els.authPasswordToggle.title = label;
  }

  function togglePasswordVisibility() {
    setPasswordVisible(els.authPassword.type === "password");
    els.authPassword.focus({ preventScroll: true });
  }

  function setBusy(value) {
    busy = value;
    els.authSubmit.disabled = value;
    if (!value) {
      els.authSubmit.textContent = mode === "register" ? "Зарегистрироваться" : "Войти";
    }
  }

  function describeError(error) {
    if (error instanceof ApiError) {
      if (error.code === ERROR_CODES.AUTHENTICATION_FAILED || error.status === 401) {
        return "Неверный логин или пароль.";
      }
      if (error.code === ERROR_CODES.CONFLICT) {
        return "Такой логин уже занят. Попробуйте другой.";
      }
      if (error.code === ERROR_CODES.VALIDATION_ERROR || error.status === 422) {
        return "Проверьте логин (3–50 символов латиницей), имя (до 50) и пароль (8–128).";
      }
      if (error.code === ERROR_CODES.SERVICE_UNAVAILABLE || error.status === 503) {
        return `${error.message}. Сервер временно недоступен — попробуйте ещё раз через минуту.`;
      }
      return error.message;
    }
    return error?.message || "Не удалось выполнить вход.";
  }

  function validate() {
    const login = els.authLogin.value.trim();
    const userName = els.authUserName.value.trim();
    const password = els.authPassword.value;

    if (
      login.length < LIMITS.LOGIN_MIN ||
      login.length > LIMITS.LOGIN_MAX ||
      !LOGIN_PATTERN.test(login)
    ) {
      return "Логин: 3–50 символов, латиница, цифры, точка, дефис или подчёркивание.";
    }
    if (
      mode === "register" &&
      (userName.length < LIMITS.USER_NAME_MIN || userName.length > LIMITS.USER_NAME_MAX)
    ) {
      return "Укажите имя от 1 до 50 символов.";
    }
    if (password.length < LIMITS.PASSWORD_MIN || password.length > LIMITS.PASSWORD_MAX) {
      return "Пароль должен содержать от 8 до 128 символов.";
    }
    return "";
  }

  async function submit(event) {
    event.preventDefault();
    if (busy || checking) {
      return;
    }
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }

    const payload = {
      login: els.authLogin.value.trim(),
      password: els.authPassword.value,
    };
    if (mode === "register") {
      payload.userName = els.authUserName.value.trim();
    }

    setError("");
    setBusy(true);
    els.authSubmit.textContent = "Подождите…";
    try {
      const result = mode === "register" ? await api.register(payload) : await api.login(payload);
      if (!result?.user) {
        throw new Error("Сервер не вернул профиль пользователя.");
      }
      await enterApp(result.user);
    } catch (error) {
      setError(describeError(error));
    } finally {
      setBusy(false);
    }
  }

  /** Пробует восстановить сессию из HttpOnly-cookie при загрузке страницы. */
  async function restore() {
    try {
      const profile = await api.me({ probe: true });
      await enterApp(profile);
    } catch (error) {
      if (error instanceof ApiError && error.isNetwork) {
        showToast("Сервер недоступен. Проверьте соединение.", "error");
      }
    } finally {
      checking = false;
      // Форма входа показывается только после проверки cookie, поэтому окно
      // авторизации не мелькает при перезагрузке страницы с активной сессией.
      if (els.app.hidden && els.auth.hidden) {
        els.auth.hidden = false;
      }
      if (els.boot) {
        els.boot.hidden = true;
      }
      if (!els.auth.hidden) {
        els.authLogin.focus();
      }
    }
  }

  function handleSessionExpired() {
    if (closing) {
      return;
    }
    closing = true;
    try {
      resetSession({ message: "Сессия истекла. Войдите снова." });
    } finally {
      closing = false;
    }
  }

  async function logout() {
    try {
      await api.logout();
    } catch (error) {
      if (!(error instanceof ApiError && error.isUnauthorized)) {
        showToast(error?.message || "Не удалось завершить сессию на сервере.", "error");
      }
    }
    resetSession({ announcement: "Вы вышли из аккаунта." });
  }

  function toggleMode() {
    setMode(mode === "register" ? "login" : "register");
    els.authLogin.focus();
  }

  return {
    setMode,
    setError,
    setBusy,
    submit,
    restore,
    logout,
    toggleMode,
    togglePasswordVisibility,
    setPasswordVisible,
    handleSessionExpired,
    setChecking(value) {
      checking = value;
    },
    get mode() {
      return mode;
    },
    get busy() {
      return busy;
    },
    get checking() {
      return checking;
    },
  };
}