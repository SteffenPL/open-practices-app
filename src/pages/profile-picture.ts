export async function prepareProfilePicture(file: File): Promise<string> {
  if (!['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(file.type)) {
    throw new Error('Choose a JPEG, PNG, WebP, or GIF image.')
  }
  if (file.size > 12 * 1024 * 1024) throw new Error('Choose an image smaller than 12 MB.')
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error('This image could not be opened. Try another file.')
  })
  try {
    const canvas = document.createElement('canvas')
    const side = Math.min(bitmap.width, bitmap.height)
    canvas.width = canvas.height = Math.min(side, 256)
    const context = canvas.getContext('2d')
    if (!context) throw new Error('This browser could not prepare the image.')
    context.imageSmoothingQuality = 'high'
    context.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, canvas.width, canvas.height)
    return canvas.toDataURL('image/png')
  } finally {
    bitmap.close()
  }
}
