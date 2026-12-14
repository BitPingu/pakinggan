import { Bookmark, BookmarkCheck, LoaderCircle } from 'lucide-react'

interface CollectionButtonProps {
  isSaved: boolean
  isLoading?: boolean
  onClick: () => void
}

// Displays a button for saving or removing an item from the user's collection.
function CollectionButton({
  isSaved,
  isLoading = false,
  onClick,
}: CollectionButtonProps) {
  const label = isSaved ? 'Remove from collection' : 'Save to collection'

  return (
    <button
      type="button"
      className={`collection-icon-button${isSaved ? ' saved' : ''}`}
      onClick={onClick}
      disabled={isLoading}
      aria-label={isLoading ? 'Updating collection' : label}
      title={isLoading ? 'Updating collection' : label}
      aria-pressed={isSaved}
    >
      {isLoading ? (
        <LoaderCircle size={18} />
      ) : isSaved ? (
        <BookmarkCheck size={18} />
      ) : (
        <Bookmark size={18} />
      )}
    </button>
  )
}

export default CollectionButton
