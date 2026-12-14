import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import './HistoryCard.css'

interface HistoryCardProps {
  title: string
  subtitle: string
  playedAt: string
  icon: LucideIcon
  imageUrl?: string | null
  action?: ReactNode
  isSaved?: boolean
}

// Displays a listening history entry with its playback date and actions.
function HistoryCard({
  title,
  subtitle,
  playedAt,
  icon: Icon,
  imageUrl,
  action,
  isSaved = false,
}: HistoryCardProps) {
  return (
    <div className={`history-card${isSaved ? ' saved' : ''}`}>
      {/* Displays artwork or a placeholder icon. */}
      <div className="history-card-artwork">
        {imageUrl ? <img src={imageUrl} alt="" /> : <Icon size={28} />}
      </div>

      {/* Displays the track information. */}
      <div className="history-card-info">
        <h3 className="history-card-title">{title}</h3>
        <p className="history-card-subtitle">{subtitle}</p>
      </div>

      {/* Displays the playback date and optional actions. */}
      <div className="history-card-actions">
        <span className="history-card-date">{playedAt}</span>
        {action}
      </div>
    </div>
  )
}

export default HistoryCard
