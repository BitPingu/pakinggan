// Formats a duration in milliseconds as minutes and seconds.
function formatDuration(duration: number | null): string | null {
  if (duration === null) return null

  const totalSeconds = Math.floor(duration / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = String(totalSeconds % 60).padStart(2, '0')

  return `${minutes}:${seconds}`
}

export default formatDuration
