// VirusMotif — photorealistic coronavirus particle render
// (public/coronavirus-particle.webp, transparent background,
// supplied by Rehan 27 Dec 2026; resized from the 2.6 MB original
// to a 512px WebP for the web). Used as the visual accent on hero
// cards, the district panel and the sign-in dialog — same places
// the old cartoon SVG motif appeared.
export default function VirusMotif({
  size = 120,
  className = '',
}: {
  size?: number
  className?: string
}) {
  return (
    <img
      src="/coronavirus-particle.webp"
      alt="Photorealistic coronavirus particle"
      width={size}
      height={size}
      loading="lazy"
      draggable={false}
      className={className}
      style={{
        width: size,
        height: size,
        objectFit: 'contain',
        filter: 'drop-shadow(0 10px 24px rgba(220, 38, 38, 0.35))',
      }}
    />
  )
}
