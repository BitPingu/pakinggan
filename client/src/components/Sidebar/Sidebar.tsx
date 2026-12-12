import {
  Menu,
  Disc3,
  History,
  LayoutDashboard,
  LogOut,
  Music,
  Music2,
  Settings,
  Users,
} from 'lucide-react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import './Sidebar.css'

interface SidebarProps {
  isCollapsed: boolean
  onToggle: () => void
}

// Defines the navigation sections displayed in the sidebar.
const navigationSections = [
  {
    heading: 'OVERVIEW',
    items: [{ label: 'Dashboard', icon: LayoutDashboard, path: '/dashboard' }],
  },
  {
    heading: 'LIBRARY',
    items: [
      { label: 'Artists', icon: Users, path: '/artists' },
      { label: 'Albums', icon: Disc3, path: '/albums' },
      { label: 'Tracks', icon: Music2, path: '/tracks' },
    ],
  },
  {
    heading: 'LISTENING',
    items: [
      { label: 'Now Playing', icon: Music, path: '/now-playing' },
      { label: 'Listening History', icon: History, path: '/history' },
    ],
  },
]

// Displays application navigation, branding, and the authenticated user's profile.
function Sidebar({ isCollapsed, onToggle }: SidebarProps) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  // Confirms logout before clearing the session.
  function handleLogout() {
    const confirmed = window.confirm(
      'Are you sure you want to log out of your account?',
    )

    if (!confirmed) {
      return
    }

    navigate('/', { replace: true })
    logout()
  }

  return (
    <aside className={`sidebar ${isCollapsed ? 'collapsed' : ''}`}>
      {/* Application branding */}
      <div className="sidebar-brand">
        <Link to="/" className="sidebar-brand-link" aria-label="home">
          <span className="brand-icon">
            <Music2 size={19} strokeWidth={2} aria-hidden="true" />
          </span>
          <span className="brand-name">pakinggan</span>
        </Link>
        <button
          className="sidebar-toggle"
          type="button"
          onClick={onToggle}
          aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!isCollapsed}
          title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          <Menu size={18} aria-hidden="true" />
        </button>
      </div>

      {/* Navigation */}
      {navigationSections.map((section) => (
        <div className="sidebar-section" key={section.heading}>
          <p className="sidebar-heading">{section.heading}</p>

          <nav className="sidebar-nav" aria-label={section.heading}>
            {section.items.map((item) => {
              const Icon = item.icon

              return (
                <NavLink
                  key={item.label}
                  to={item.path}
                  end={item.path === '/dashboard'}
                  className={({ isActive }) =>
                    `nav-item ${isActive ? 'active' : ''}`
                  }
                  title={isCollapsed ? item.label : undefined}
                  aria-label={isCollapsed ? item.label : undefined}
                >
                  <Icon
                    className="nav-icon"
                    size={18}
                    strokeWidth={1.8}
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </NavLink>
              )
            })}
          </nav>
        </div>
      ))}

      {/* User profile section */}
      <div className="sidebar-bottom">
        <Link
          to={`/${user?.username}`}
          className="profile-link"
          aria-label="View public profile"
          title="View public profile"
        >
          <div className="profile-avatar">
            {user?.username.charAt(0).toUpperCase() ?? '?'}
          </div>

          <div className="profile-info">
            <span>{user?.username}</span>
            <span className="profile-subtitle">Profile</span>
          </div>
        </Link>

        <div className="profile-actions">
          <button
            className="profile-settings"
            type="button"
            onClick={() => navigate('/settings')}
            aria-label="Account settings"
            title="Account settings"
          >
            <Settings size={18} strokeWidth={2} aria-hidden="true" />
          </button>

          <button
            className="profile-logout"
            type="button"
            onClick={handleLogout}
            aria-label="Log out"
            title="Log out"
          >
            <LogOut
              className="profile-logout-icon"
              size={18}
              strokeWidth={2}
              aria-hidden="true"
            />
          </button>
        </div>
      </div>
    </aside>
  )
}

export default Sidebar
