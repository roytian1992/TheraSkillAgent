// Move to the result of an explicit action without jumping on later background updates.
export function showResult(node: HTMLElement | null) {
  if (!node) return
  const rect = node.getBoundingClientRect()
  const top = window.innerWidth <= 1024 ? 130 : 82
  node.focus({ preventScroll: true })
  if (rect.top < top || rect.top + Math.min(rect.height, 230) > window.innerHeight) {
    node.scrollIntoView({ block: 'start' })
  }
}
