import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import './MusicCard.css'

interface MusicCardProps {
  title: string
  subtitle?: string
  imageUrl?: string | null
  icon: LucideIcon
  action?: ReactNode
  isSaved?: boolean
}

// Displays a reusable card for an artist, album, or track.
function MusicCard({
  title,
  subtitle,
  imageUrl,
  icon: Icon,
  action,
  isSaved = false,
}: MusicCardProps) {
  return (
    <div className={`music-card${isSaved ? ' saved' : ''}`}>
      {/* Displays artwork or a placeholder icon */}
      <div className="music-card-artwork">
        {imageUrl ? <img src={imageUrl} alt="" /> : <Icon size={28} />}
      </div>

      {/* Displays the music item's title and metadata */}
      <div className="music-card-info">
        <h3 className="music-card-title">{title}</h3>
        {subtitle && <p className="music-card-subtitle">{subtitle}</p>}
      </div>

      {/* Displays optional card actions */}
      {action && <div className="music-card-actions">{action}</div>}
    </div>
  )
}

export default MusicCard
