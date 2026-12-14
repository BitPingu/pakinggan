import { useEffect, useState, type ReactNode } from 'react'
import Sidebar from '../Sidebar/Sidebar'
import MobileNavigation from '../MobileNavigation/MobileNavigation'
import './AppLayout.css'

interface AppLayoutProps {
  children: ReactNode
}

const TABLET_QUERY = '(min-width: 601px) and (max-width: 1024px)'

// Provides the shared layout used across all application pages.
function AppLayout({ children }: AppLayoutProps) {
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(
    () => localStorage.getItem('sidebar-collapsed') === 'true',
  )
  const [isTablet, setIsTablet] = useState(
    () => window.matchMedia(TABLET_QUERY).matches,
  )
  const [isTabletSidebarCollapsed, setIsTabletSidebarCollapsed] = useState(true)

  useEffect(() => {
    const mediaQuery = window.matchMedia(TABLET_QUERY)

    function handleMediaChange(event: MediaQueryListEvent) {
      setIsTablet(event.matches)
    }

    mediaQuery.addEventListener('change', handleMediaChange)

    return () => {
      mediaQuery.removeEventListener('change', handleMediaChange)
    }
  }, [])

  const isCollapsed = isTablet ? isTabletSidebarCollapsed : isSidebarCollapsed

  // Toggles the sidebar using the preference for the current screen size.
  function toggleSidebar() {
    if (isTablet) {
      setIsTabletSidebarCollapsed((current) => !current)
      return
    }

    setIsSidebarCollapsed((current) => {
      const next = !current
      localStorage.setItem('sidebar-collapsed', String(next))
      return next
    })
  }

  return (
    <div className={`app-layout ${isCollapsed ? 'sidebar-collapsed' : ''}`}>
      <Sidebar isCollapsed={isCollapsed} onToggle={toggleSidebar} />

      <main className="main-content">{children}</main>

      <MobileNavigation />
    </div>
  )
}

export default AppLayout
