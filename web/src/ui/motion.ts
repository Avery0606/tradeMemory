const system = matchMedia('(prefers-reduced-motion: reduce)')
const root = document.documentElement
const playing = new Map<Element, Animation>()
export const canMove = () => !document.hidden && !system.matches && root.dataset.motion !== 'reduce'

function interrupt() {
  if (!canMove()) {
    playing.forEach(animation => animation.cancel())
    playing.clear()
    document.dispatchEvent(new Event('motionstop'))
  }
}
system.addEventListener('change', interrupt)
document.addEventListener('visibilitychange', interrupt)
new MutationObserver(interrupt).observe(root, { attributes: true, attributeFilter: ['data-motion'] })

// A new gesture takes over immediately. Completion only releases visual state.
export function play(el: Element | null | undefined, frames: Keyframe[], duration: number, delay = 0) {
  if (!el || !canMove() || !el.animate) return
  playing.get(el)?.cancel()
  const animation = el.animate(frames, {
    duration, delay, fill: 'backwards', easing: getComputedStyle(root).getPropertyValue('--ease').trim()
  })
  playing.set(el, animation)
  animation.onfinish = animation.oncancel = () => {
    if (playing.get(el) === animation) playing.delete(el)
  }
  return animation
}

export function highlight(el?: Element | null) {
  play(el, [{ backgroundColor: '#f6d5aa' }, {}], 620)
}
