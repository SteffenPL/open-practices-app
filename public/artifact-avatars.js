for (const image of document.querySelectorAll('img[data-avatar-image]')) {
  const hideBrokenImage = () => {
    if (!image.naturalWidth) image.hidden = true
  }
  image.addEventListener('error', hideBrokenImage)
  if (image.complete) hideBrokenImage()
}
