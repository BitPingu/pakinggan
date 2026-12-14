import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

// Scrolls to the top whenever navigation occurs.
function ScrollToTop() {
  const location = useLocation()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.key])

  return null
}

export default ScrollToTop
