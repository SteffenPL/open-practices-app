(() => {
  const target = document.getElementById('share-landing')?.dataset.appRedirect
  if (target && target.startsWith('/#/')) window.location.replace(target)
})()
