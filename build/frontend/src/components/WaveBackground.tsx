// WaveBackground — soft flowing curved waves (silk-like folds) as a
// subtle SVG layer. Colour comes from the parent via currentColor, so
// the same layer reads as faint white curves on a black hero card and
// faint grey curves on a light page. Purely decorative.
export default function WaveBackground({ className = '' }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 800 200"
      preserveAspectRatio="none"
      aria-hidden="true"
      role="presentation"
    >
      <path
        d="M0,55 C150,15 300,95 450,55 C600,15 700,75 800,45 L800,200 L0,200 Z"
        fill="currentColor"
        opacity="0.05"
      />
      <path
        d="M0,105 C180,65 320,145 480,105 C640,65 720,125 800,95 L800,200 L0,200 Z"
        fill="currentColor"
        opacity="0.06"
      />
      <path
        d="M0,150 C200,120 380,180 560,150 C680,130 740,160 800,145 L800,200 L0,200 Z"
        fill="currentColor"
        opacity="0.07"
      />
    </svg>
  )
}
