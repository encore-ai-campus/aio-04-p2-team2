// Track requests to this app's API in one place so every save, delete, upload,
// and follow-up read keeps the same loading indicator visible.
let pending = 0
const listeners = new Set()
let installed = false

export const subscribeApiLoading = listener => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const isApiLoading = () => pending > 0

function changePending(amount) {
  const wasLoading = isApiLoading()
  pending += amount
  if (wasLoading !== isApiLoading()) listeners.forEach(listener => listener())
}

export function beginApiLoading() {
  changePending(1)
  let finished = false
  return () => {
    if (finished) return
    finished = true
    changePending(-1)
  }
}

export function installApiLoading() {
  if (installed) return
  installed = true
  const originalFetch = window.fetch.bind(window)
  window.fetch = (input, options) => {
    const url = new URL(input instanceof Request ? input.url : input, window.location.href)
    if (url.origin !== window.location.origin || !url.pathname.startsWith('/api/')) {
      return originalFetch(input, options)
    }
    const finish = beginApiLoading()
    try {
      return Promise.resolve(originalFetch(input, options)).finally(finish)
    } catch (error) {
      finish()
      throw error
    }
  }
}
