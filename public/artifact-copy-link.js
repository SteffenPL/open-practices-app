function actionButton(label, className, count, active, disabled = false) {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = className
  button.textContent = `${label} · ${count}`
  button.setAttribute('aria-pressed', String(Boolean(active)))
  button.disabled = disabled
  return button
}

function formatLocalTimes() {
  for (const time of document.querySelectorAll('time[data-local-time][datetime]')) {
    const date = new Date(time.dateTime)
    if (!Number.isFinite(date.getTime())) continue
    const parts = new Intl.DateTimeFormat('en-US', {
      year: 'numeric', month: '2-digit', day: '2-digit', hour: 'numeric', minute: '2-digit', hour12: true,
    }).formatToParts(date)
    const part = name => parts.find(value => value.type === name)?.value || ''
    time.textContent = `${part('year')}-${part('month')}-${part('day')} ${part('hour')}:${part('minute')} ${part('dayPeriod')}`
  }
}

function prepareShareLinks() {
  for (const link of document.querySelectorAll('a.artifact-share[data-share-url]')) {
    link.addEventListener('click', async event => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      event.preventDefault()
      const absoluteUrl = new URL(link.dataset.shareUrl || link.href, location.origin).href
      link.parentElement?.querySelectorAll(':scope > .artifact-share-feedback').forEach(node => node.remove())
      const feedback = document.createElement('span')
      feedback.className = 'artifact-share-feedback'
      feedback.setAttribute('role', 'status')
      feedback.setAttribute('aria-live', 'polite')
      link.after(feedback)
      try {
        if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable')
        await navigator.clipboard.writeText(absoluteUrl)
        feedback.textContent = 'Copied'
        window.setTimeout(() => feedback.remove(), 2500)
      } catch {
        const fallback = document.createElement('input')
        fallback.className = 'artifact-share-fallback'
        fallback.type = 'text'
        fallback.readOnly = true
        fallback.value = absoluteUrl
        fallback.setAttribute('aria-label', link.dataset.shareLabel || 'Share URL')
        const close = document.createElement('button')
        close.type = 'button'
        close.className = 'artifact-share-close'
        close.textContent = 'Close'
        close.setAttribute('aria-label', 'Close share link')
        close.addEventListener('click', () => { feedback.remove(); link.focus() })
        feedback.replaceChildren(document.createTextNode('Copy this link: '), fallback, close)
        fallback.focus()
        fallback.select()
      }
    })
  }
}

async function loadActions(actionRoot, actionBar) {
  const actionId = actionRoot.dataset.actionId
  const targetType = actionRoot.dataset.actionType
  const apiUrl = `/api/${targetType}/${encodeURIComponent(actionId)}`
  const ownerBar = actionRoot.querySelector('[data-action-owner]')
  try {
    const response = await fetch(`${apiUrl}?actions=1`, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
    if (!response.ok) return
    const payload = await response.json()
    const item = payload.item || {}
    const canReact = Boolean(item.viewer_can_react)
    const like = actionButton('Like', 'artifact-like', item.like_count ?? 0, item.liked_by_me, !canReact)
    const use = actionButton('Use it', 'artifact-use', item.use_count ?? 0, item.used_by_me, !canReact)
    like.addEventListener('click', () => toggleReaction(like, apiUrl, 'like'))
    use.addEventListener('click', () => toggleReaction(use, apiUrl, 'use'))
    const reply = document.createElement('a')
    const arrow = document.createElement('span')
    arrow.setAttribute('aria-hidden', 'true')
    arrow.textContent = '→'
    reply.className = 'artifact-reply'
    reply.href = targetType === 'artifacts'
      ? `/#/?about=${encodeURIComponent(actionId)}`
      : `/#/?parent=${encodeURIComponent(actionId)}`
    reply.append(arrow, document.createTextNode(' Reply'))
    const useReplyGroup = document.createElement('span')
    useReplyGroup.className = 'artifact-use-reply-group'
    useReplyGroup.append(use, reply)
    actionBar.replaceChildren(like, useReplyGroup)
    if (!canReact) {
      const signIn = document.createElement('a')
      signIn.href = '/auth/google/start'
      signIn.textContent = 'Sign in to react'
      signIn.className = 'artifact-signin-action'
      actionBar.append(signIn)
    }
    const metadata = actionRoot.querySelector('[data-artifact-metadata]')
    if (metadata && item.viewer_can_edit) {
      metadata.dataset.owner = 'true'
      metadata.dispatchEvent(new Event('artifact-owner'))
    }
    if (item.viewer_can_edit) {
      const edit = document.createElement('a')
      edit.href = `/#/${targetType}/${encodeURIComponent(actionId)}?edit=1`
      edit.textContent = 'Edit'
      edit.className = 'artifact-owner-action'
      ownerBar?.append(edit)
    }
    if (item.viewer_can_delete) {
      const remove = document.createElement('button')
      remove.type = 'button'
      remove.textContent = 'Delete'
      remove.className = 'artifact-owner-action'
      remove.addEventListener('click', () => void deleteItem(remove, apiUrl, targetType))
      ownerBar?.append(remove)
    }
  } catch {
    // The permanent page remains readable when the interactive app is unavailable.
  }
}

async function toggleReaction(button, artifactUrl, reaction) {
  const active = button.getAttribute('aria-pressed') === 'true'
  button.disabled = true
  try {
    const response = await fetch(`${artifactUrl}/${reaction}`, {
      method: active ? 'DELETE' : 'POST',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    })
    const payload = await response.json()
    if (!response.ok) throw new Error(payload.error || 'Could not update reaction.')
    button.textContent = `${reaction === 'like' ? 'Like' : 'Use it'} · ${payload.count}`
    button.setAttribute('aria-pressed', String(Boolean(payload.active)))
  } catch {
    button.title = 'Sign in to react or try again.'
  } finally {
    button.disabled = false
  }
}

async function deleteItem(button, apiUrl, targetType) {
  if (!window.confirm(`Delete this ${targetType === 'artifacts' ? 'artifact' : 'Practice'}? Its public content will be removed.`)) return
  button.disabled = true
  try {
    const response = await fetch(apiUrl, { method: 'DELETE', credentials: 'same-origin', headers: { Accept: 'application/json' } })
    if (!response.ok) throw new Error('Could not delete this item.')
    location.reload()
  } catch {
    button.disabled = false
    button.title = 'Could not delete this item. Try again.'
  }
}

for (const actionBar of document.querySelectorAll('[data-action-bar]')) {
  const actionRoot = actionBar.closest('[data-action-id]')
  if (actionRoot) void loadActions(actionRoot, actionBar)
}

formatLocalTimes()
prepareShareLinks()
