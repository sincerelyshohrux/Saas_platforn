/** Authenticated downloads go through axios blobs, never a plain <a href> (the token is not a cookie). */

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

/**
 * Open a PDF in a new tab. The window is opened synchronously inside the click handler
 * (pop-up blockers allow that), then pointed at the blob once it has loaded.
 */
export async function openBlobInNewTab(load: () => Promise<Blob>): Promise<void> {
  const win = window.open('', '_blank')
  try {
    const blob = await load()
    const url = URL.createObjectURL(blob)
    if (win) {
      win.location.href = url
    } else {
      window.location.assign(url)
    }
    setTimeout(() => URL.revokeObjectURL(url), 5 * 60_000)
  } catch (error) {
    win?.close()
    throw error
  }
}
