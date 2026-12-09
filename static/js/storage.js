// Fall back to per-visit memory when browser storage is unavailable.
const memory = new Map();
let available = true;

export function read(key, validate, fallback) {
  if (memory.has(key)) return memory.get(key);
  if (!available) return fallback;
  try {
    const saved = localStorage.getItem(key);
    if (saved === null) return fallback;
    const value = JSON.parse(saved);
    if (!validate(value)) throw new TypeError("Unexpected saved value");
    return value;
  } catch (error) {
    // Invalid JSON or a blocked read gets an explicit fresh-state fallback.
    if (!(error instanceof SyntaxError || error instanceof TypeError)) available = false;
    return fallback;
  }
}

// Retain the visit's changes even if browser storage is blocked.
export function write(key, value) {
  memory.set(key, value);
  if (!available) return false;
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    // Keep this visit interactive even if saved preferences cannot be updated.
    available = false;
    return false;
  }
}
