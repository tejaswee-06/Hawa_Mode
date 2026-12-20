/*
 * Hawa Mode mark: three air currents that read as routes, ending in a gold destination point.
 * "Hawa" is Hindi/Marathi for air.
 */
export const AIR_PATHS = [
  'M-18 -7 C-10 -13 -2 -1 6 -7 S16 -11 18 -9',
  'M-18 2 C-10 -4 -2 8 6 2',
  'M-18 11 C-12 7 -6 14 0 11',
]

export function HawaLogo({ size = 34, className = '' }) {
  return (
    <svg className={`hawa-logo ${className}`} viewBox="-24 -24 48 48" width={size} height={size} aria-hidden="true">
      <circle r="22.5" className="hawa-logo__disc" />
      <g className="hawa-logo__air" fill="none" strokeWidth="3.2" strokeLinecap="round">
        {AIR_PATHS.map((d) => (
          <path key={d} d={d} pathLength="1" />
        ))}
      </g>
      <circle cx="13" cy="2" r="3.4" className="hawa-logo__dot" />
    </svg>
  )
}

export function Wordmark() {
  return (
    <span className="wordmark">
      <HawaLogo />
      <span className="wordmark__text">
        HAWA <span>MODE</span>
      </span>
    </span>
  )
}
