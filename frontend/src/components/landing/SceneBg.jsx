/** Section background that ripples in (see lib/transitions.js → rippleWipe). */
export default function SceneBg({ children, className = '' }) {
  return (
    <>
      <div className={`scene-bg ${className}`} aria-hidden="true">
        {children}
      </div>
      <svg className="wipe-rings" aria-hidden="true">
        <circle className="wipe-ring" cx="50%" cy="0" r="0" />
        <circle className="wipe-ring wipe-ring--2" cx="50%" cy="0" r="0" />
      </svg>
    </>
  )
}
