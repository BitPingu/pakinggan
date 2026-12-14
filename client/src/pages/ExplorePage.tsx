import { Link } from 'react-router-dom'
import { Disc3, Music2, Users } from 'lucide-react'
import { useLibrary } from '../hooks/useLibrary'
import PageHeader from '../components/PageHeader/PageHeader'
import '../styles/explore.css'

// Displays the shared music catalogue categories.
function ExplorePage() {
  const { artists, albums, tracks, isLoading, error } = useLibrary()

  // Defines the available music catalogue categories.
  const categories = [
    {
      title: 'Artists',
      description: 'Discover artists in the music catalogue.',
      count: artists.length,
      icon: Users,
      path: '/artists',
    },
    {
      title: 'Albums',
      description: 'Browse albums and their artists.',
      count: albums.length,
      icon: Disc3,
      path: '/albums',
    },
    {
      title: 'Tracks',
      description: 'Explore tracks across the catalogue.',
      count: tracks.length,
      icon: Music2,
      path: '/tracks',
    },
  ]

  return (
    <div className="explore-page">
      <PageHeader
        eyebrow="EXPLORE"
        title="Discover Music"
        description="Explore artists, albums, and tracks in the pakinggan music catalogue."
      />

      {error ? (
        <div className="explore-error" role="alert">
          {error}
        </div>
      ) : (
        <section className="explore-categories">
          <h2>Browse Categories</h2>

          <div className="explore-category-grid">
            {categories.map((category) => {
              const Icon = category.icon

              return (
                <Link
                  key={category.title}
                  to={category.path}
                  className="explore-category-card"
                >
                  <div className="explore-category-header">
                    <div className="explore-category-icon">
                      <Icon size={22} />
                    </div>
                    <span className="explore-category-count">
                      {isLoading ? '...' : category.count}
                    </span>
                  </div>

                  <h3>{category.title}</h3>
                  <p>{category.description}</p>
                </Link>
              )
            })}
          </div>
        </section>
      )}
    </div>
  )
}

export default ExplorePage
