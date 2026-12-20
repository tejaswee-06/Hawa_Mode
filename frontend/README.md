# Hawa Mode — frontend

React 19 + Vite. One site:
- `/` is the cinematic landing page (GSAP, ScrollTrigger, Lenis, React Bits PixelSnow and SwarmCursor).
- `/app/*` is the application (React Router, Leaflet, ElevenLabs voice agent).

```bash
npm install
npm run dev      # http://localhost:5173 ; /api is proxied to the backend on :8000
npm run build    # writes dist/, which the backend serves (START_HAWA_MODE.bat)
```

`dist/` is kept in the repository on purpose, so the one-click launcher works without Node.js. Run `npm run build` again after changing anything in `src/`.

See `../README.md` for the full set-up, including ElevenLabs.
