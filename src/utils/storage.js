export const safeParseJson = (raw, fallback = null) => {
  if (typeof raw !== 'string' || !raw.trim()) return fallback;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : fallback;
  } catch {
    return fallback;
  }
};

export const safeGetStoredUser = () => {
  if (typeof localStorage === 'undefined') return {};
  return safeParseJson(localStorage.getItem('usuario'), {}) || {};
};

export const safeGetSessionJson = (key, fallback = null) => {
  if (typeof sessionStorage === 'undefined') return fallback;
  return safeParseJson(sessionStorage.getItem(key), fallback);
};

export const safeSetSessionJson = (key, value) => {
  if (typeof sessionStorage === 'undefined') return;
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignorar errores de cuota de almacenamiento en modo privado.
  }
};
