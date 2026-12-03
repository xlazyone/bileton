import jsQR from 'jsqr'

export function readQrFrame(source, width, height, canvas) {
  const scale = Math.min(1, 960 / Math.max(width, height))
  const readWidth = Math.max(1, Math.round(width * scale))
  const readHeight = Math.max(1, Math.round(height * scale))
  if (canvas.width !== readWidth || canvas.height !== readHeight) {
    canvas.width = readWidth
    canvas.height = readHeight
  }
  const context = canvas.getContext('2d', { willReadFrequently: true })
  context.drawImage(source, 0, 0, readWidth, readHeight)
  const pixels = context.getImageData(0, 0, readWidth, readHeight)
  return jsQR(pixels.data, readWidth, readHeight)?.data ?? null
}

export async function readQrFile(file) {
  const image = await createImageBitmap(file)
  try {
    return readQrFrame(image, image.width, image.height, document.createElement('canvas'))
  } finally {
    image.close()
  }
}
