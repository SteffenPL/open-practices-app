document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-copy-link]')
  if (!button) return
  try {
    await navigator.clipboard.writeText(new URL(button.dataset.copyLink, location.origin).href)
    button.textContent = 'Copied'
  } catch {
    button.textContent = 'Copy unavailable'
  }
})
