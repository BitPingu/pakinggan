import asyncio
import logging

from app.services.catalogue_sync import sync_catalogue_metadata

# Configures logging for the scheduled synchronization job.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


# Runs catalogue metadata synchronization and logs the results.
async def main() -> None:
    results = await sync_catalogue_metadata()

    logger.info(
        "Catalogue synchronization completed. "
        "Artists synchronized: %s, Albums synchronized: %s",
        results["artists_synced"],
        results["albums_synced"],
    )


# Starts the synchronization job when executed directly.
if __name__ == "__main__":
    asyncio.run(main())
