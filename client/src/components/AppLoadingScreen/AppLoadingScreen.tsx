import { Disc3 } from 'lucide-react'
import './AppLoadingScreen.css'

function AppLoadingScreen() {
  return (
    <main className="app-loading-screen">
      <div className="app-loading-content">
        <div className="app-loading-brand">
          <Disc3 size={36} />
          <h1>Loading...</h1>
        </div>

        <p>Getting your music ready...</p>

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
