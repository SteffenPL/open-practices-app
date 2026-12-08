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

function actionButton(label, className, count, active, disabled = false) {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = className
  button.textContent = `${label} · ${count}`
  button.setAttribute('aria-pressed', String(Boolean(active)))
  button.disabled = disabled
  return button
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
    const editTimeLeft = item.edit_until ? Date.parse(item.edit_until) - Date.now() : Infinity
    if (item.viewer_can_edit && editTimeLeft > 0) {
      const edit = document.createElement('a')
      edit.href = `/#/${targetType}/${encodeURIComponent(actionId)}?edit=1`
      edit.textContent = 'Edit'
      edit.className = 'artifact-owner-action'
      ownerBar?.append(edit)
      if (Number.isFinite(editTimeLeft)) window.setTimeout(() => edit.remove(), editTimeLeft)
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
