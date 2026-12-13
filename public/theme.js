// Apply the preference before either the app or a public artifact paints.
{
  const system = window.matchMedia('(prefers-color-scheme: dark)')
  function applyTheme() {
    let preference
    try { preference = localStorage.getItem('open-practices-theme') } catch { /* Storage is optional. */ }
    document.documentElement.classList.toggle('dark', preference ? preference === 'dark' : system.matches)
  }
  applyTheme()
  system.addEventListener('change', applyTheme)
  window.addEventListener('storage', applyTheme)
}
