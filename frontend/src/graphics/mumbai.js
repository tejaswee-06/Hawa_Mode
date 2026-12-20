/*
 * A stylised Mumbai used by the hero and the insights map.
 * 600 × 1000 units, north at the top. It is an illustration, not a survey-accurate map:
 * place positions are approximate and only meant to be recognisable.
 */
export const LAND =
  'M150 0 C140 90 176 150 160 222 C150 292 190 330 202 380 C214 420 176 442 206 470 C236 500 252 522 232 560 C214 600 246 640 256 690 C264 740 238 790 262 840 C280 900 300 950 312 1000 L360 1000 C366 940 390 880 402 820 C420 740 430 660 442 600 C452 520 472 460 522 400 C562 340 600 262 600 200 L600 0 Z'

// Mithi river / Mahim creek cutting in from the bay.
export const CREEK = 'M206 470 C250 468 300 452 344 430 C380 414 410 418 440 404'

export const PLACES = {
  goregaon: { x: 302, y: 82, label: 'Goregaon' },
  andheri: { x: 318, y: 196, label: 'Andheri' },
  santacruz: { x: 300, y: 300, label: 'Santacruz' },
  bandra: { x: 256, y: 388, label: 'Bandra' },
  kurla: { x: 430, y: 420, label: 'Kurla' },
  mahim: { x: 272, y: 478, label: 'Mahim' },
  dadar: { x: 320, y: 526, label: 'Dadar' },
  worli: { x: 266, y: 584, label: 'Worli' },
  parel: { x: 330, y: 630, label: 'Parel' },
  byculla: { x: 368, y: 726, label: 'Byculla' },
  fort: { x: 340, y: 868, label: 'Fort' },
}

// Road network: quadratic segments between places (x1 y1 cx cy x2 y2).
const seg = (a, b, bend = 0) => {
  const A = PLACES[a]
  const B = PLACES[b]
  const mx = (A.x + B.x) / 2 + bend
  const my = (A.y + B.y) / 2
  return `M${A.x} ${A.y} Q${mx} ${my} ${B.x} ${B.y}`
}

export const ROADS = [
  seg('goregaon', 'andheri', 14),
  seg('andheri', 'santacruz', -10),
  seg('santacruz', 'bandra', 8),
  seg('andheri', 'kurla', 30),
  seg('santacruz', 'kurla', 20),
  seg('bandra', 'kurla', 18),
  seg('bandra', 'mahim', -16),
  seg('kurla', 'dadar', -20),
  seg('mahim', 'dadar', 6),
  seg('dadar', 'parel', 10),
  seg('worli', 'parel', -6),
  seg('mahim', 'worli', -14),
  seg('parel', 'byculla', 6),
  seg('byculla', 'fort', -12),
  seg('worli', 'byculla', 30),
]

// The Bandra–Worli Sea Link, drawn over water.
export const SEA_LINK = 'M240 400 C206 452 214 520 252 576'

// Highlighted journeys in the hero (drawn with flowing dashes).
export const JOURNEYS = [
  { id: 'fast', color: 'var(--gold)', d: `M${PLACES.dadar.x} ${PLACES.dadar.y} Q296 500 ${PLACES.mahim.x} ${PLACES.mahim.y} Q258 430 ${PLACES.bandra.x} ${PLACES.bandra.y}` },
  { id: 'clean', color: 'var(--olive)', d: `M${PLACES.dadar.x} ${PLACES.dadar.y} Q372 470 ${PLACES.kurla.x} ${PLACES.kurla.y} Q330 380 ${PLACES.bandra.x} ${PLACES.bandra.y}` },
  { id: 'alt', color: 'var(--terracotta)', d: `M${PLACES.goregaon.x} ${PLACES.goregaon.y} Q330 140 ${PLACES.andheri.x} ${PLACES.andheri.y} Q296 248 ${PLACES.santacruz.x} ${PLACES.santacruz.y}` },
]
