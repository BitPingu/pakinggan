import { useState } from 'react'
import {
  Compass,
  History,
  House,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  Music,
  Settings,
  Users,
} from 'lucide-react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import './MobileNavigation.css'

// Provides fixed bottom navigation for mobile screens.
function MobileNavigation() {
  const [isMoreOpen, setIsMoreOpen] = useState(false)
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const isMoreActive = ['/history', '/settings'].some(
    (path) => location.pathname === path,
  )

  // Confirms logout before clearing the session.
  function handleLogout() {
    const confirmed = window.confirm(
      'Are you sure you want to log out of your account?',
    )

    if (!confirmed) {
      return
    }

    setIsMoreOpen(false)
    navigate('/', { replace: true })
    logout()
  }

  // Closes the More menu after navigation.
  function closeMoreMenu() {
    setIsMoreOpen(false)
  }

  return (
    <>
      {isMoreOpen && (
        <button
          className="mobile-more-backdrop"
          type="button"
          aria-label="Close navigation menu"
          onClick={closeMoreMenu}
        />
      )}

      {isMoreOpen && (
        <div className="mobile-more-menu">
          <nav aria-label="Additional navigation">
            <Link to="/" onClick={closeMoreMenu}>
              <House size={18} aria-hidden="true" />
              Home
            </Link>

            <NavLink to="/history" onClick={closeMoreMenu}>
              <History size={18} aria-hidden="true" />
              History
            </NavLink>

            <Link to={`/user/${user?.username}`} onClick={closeMoreMenu}>
              <Users size={18} aria-hidden="true" />
              Profile
            </Link>

            <button
              type="button"
              onClick={() => {
                closeMoreMenu()
                navigate('/settings')
              }}
            >
              <Settings size={18} aria-hidden="true" />
              Settings
            </button>

            <button type="button" onClick={handleLogout}>
              <LogOut size={18} aria-hidden="true" />
              Log out
            </button>
          </nav>
        </div>
      )}

      <nav className="mobile-navigation" aria-label="Main navigation">
        <NavLink to="/dashboard" end>
          <LayoutDashboard size={21} aria-hidden="true" />
          <span>Dashboard</span>
        </NavLink>

        <NavLink to="/explore">
          <Compass size={21} aria-hidden="true" />
          <span>Explore</span>
        </NavLink>

        <NavLink to="/library">
          <Library size={21} aria-hidden="true" />
          <span>Library</span>
        </NavLink>

        <NavLink to="/now-playing">
          <Music size={21} aria-hidden="true" />
          <span>Now Playing</span>
        </NavLink>

        <button
          type="button"
          className={isMoreOpen || isMoreActive ? 'active' : ''}
          onClick={() => setIsMoreOpen((current) => !current)}
          aria-expanded={isMoreOpen}
          aria-label="More navigation options"
        >
          <Menu size={21} aria-hidden="true" />
          <span>More</span>
        </button>
      </nav>
    </>
  )
}

export default MobileNavigation
