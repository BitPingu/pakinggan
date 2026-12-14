import { Music2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import './Brand.css'

// Displays the shared pakinggan logo and wordmark.
function Brand() {
  return (
    <Link to="/" className="app-brand" aria-label="home">
      <span className="app-brand-icon">
        <Music2 size={19} strokeWidth={2} aria-hidden="true" />
      </span>
      <span className="app-brand-name">pakinggan</span>
    </Link>
  )
}

export default Brand
