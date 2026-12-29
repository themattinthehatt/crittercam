export default function Badge({ label, variant, confidence }) {
  // h-auto + min-h-[var(--size)] let the pill grow past its default fixed
  // height when text wraps to multiple lines, instead of clipping it.
  let className = 'badge badge-sm h-auto min-h-[var(--size)] min-w-0 py-0.5 text-center leading-snug'

  if (variant === 'confidence') {
    className += ' whitespace-nowrap'
    if (confidence >= 0.7) className += ' badge-success'
    else if (confidence >= 0.4) className += ' badge-warning'
    else className += ' badge-error'
  } else if (variant === 'species') {
    className += ' badge-primary capitalize'
  } else if (variant === 'blank') {
    className += ' badge-neutral'
  } else if (variant === 'visits') {
    className += ' whitespace-nowrap badge-accent'
  }

  return <span className={className}>{label}</span>
}
