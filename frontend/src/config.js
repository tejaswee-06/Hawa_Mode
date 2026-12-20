/**
 * Where the landing page sends people, and where the frontend finds the API.
 *
 * APP_URL is the Hawa Mode application (this same website, under /app).
 * API_BASE is the Hawa Mode API. When the backend serves this website (START_HAWA_MODE.bat),
 * the API lives on the same server under /api, so no configuration is needed.
 * For a separate dev setup set VITE_API_BASE_URL, e.g. http://127.0.0.1:8000/api
 */
const APP_URL = (import.meta.env.VITE_APP_URL || '/app').replace(/\/$/, '')

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')

export const LINKS = {
  app: APP_URL,
  contact: `${APP_URL}/contact`,
  privacy: `${APP_URL}/help#privacy`,
  help: `${APP_URL}/help`,
}
