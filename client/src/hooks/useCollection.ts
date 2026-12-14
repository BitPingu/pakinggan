import { useContext } from 'react'
import { CollectionContext } from '../context/collection-context'

// Provides access to the personal music collection context.
export function useCollection() {
  const context = useContext(CollectionContext)

  if (!context) {
    throw new Error('useCollection must be used within a CollectionProvider')
  }

  return context
}
