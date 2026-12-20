/** localStorage / sessionStorage that never throws (private mode, blocked storage, quota). */
export function read(key, fallback, store = 'local') {
  try {
    const s = store === 'session' ? sessionStorage : localStorage
    const v = s.getItem(key)
    return v == null ? fallback : JSON.parse(v)
  } catch {
    return fallback
  }
}

export function write(key, value, store = 'local') {
  try {
    const s = store === 'session' ? sessionStorage : localStorage
    if (value === undefined) s.removeItem(key)
    else s.setItem(key, JSON.stringify(value))
  } catch {
    /* storage unavailable: the feature simply does not persist */
  }
}
