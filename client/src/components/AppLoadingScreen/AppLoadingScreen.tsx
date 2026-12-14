import { Disc3 } from 'lucide-react'
import './AppLoadingScreen.css'

interface AppLoadingScreenProps {
  message?: string
}

function AppLoadingScreen({
  message = 'Getting your music ready...',
}: AppLoadingScreenProps) {
  return (
    <main className="app-loading-screen">
      <div className="app-loading-content">
        <div className="app-loading-brand">
          <Disc3 size={36} />
          <h1>Loading...</h1>
        </div>

        <p>{message}</p>

        <div className="loading-bars" role="status" aria-label="Loading">
          <span />
          <span />
          <span />
        </div>
      </div>
    </main>
  )
}

export default AppLoadingScreen
