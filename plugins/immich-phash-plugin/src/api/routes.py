"""
FastAPI routes for the pHash plugin.

Provides REST endpoints for:
- Health checks
- Scanning for duplicates
- Comparing specific images
- Getting hash data for assets
- Managing the hash cache
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from fastapi.responses import JSONResponse
from typing import Optional, List, Dict
from datetime import datetime
import logging

from ..models.phash import (
    PHashResult,
    HealthStatus,
    ScanRequest,
    DuplicateGroup,
    DuplicatePair,
    ImageHashData,
    AssetHashRequest
)
from ..models.config import PluginConfig, get_config
from ..services.duplicate_detector import DuplicateDetector
from ..services.cache_service import HashCacheService
from ..services.immich_client import ImmichClient
from ..services.phash_service import PHashService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["pHash Plugin"])

# Dependency to get the duplicate detector
def get_detector() -> DuplicateDetector:
    """Get a duplicate detector instance."""
    return DuplicateDetector()


def get_cache() -> HashCacheService:
    """Get a cache service instance."""
    return HashCacheService()


def get_immich_client() -> ImmichClient:
    """Get an Immich client instance."""
    return ImmichClient()


def get_phash_service() -> PHashService:
    """Get a pHash service instance."""
    return PHashService()


@router.get("/health", response_model=HealthStatus)
async def health_check(
    immich_client: ImmichClient = Depends(get_immich_client),
    cache_service: HashCacheService = Depends(get_cache)
) -> HealthStatus:
    """
    Health check endpoint.
    
    Returns the health status of the plugin and its dependencies.
    """
    config = get_config()
    
    immich_connected = await immich_client.check_connection()
    immich_version = None
    
    if immich_connected:
        immich_version = await immich_client.get_server_version()
    
    cache_size = await cache_service.get_cache_size()
    
    return HealthStatus(
        status="healthy" if immich_connected else "degraded",
        version=config.__version__,
        immich_connected=immich_connected,
        immich_version=immich_version,
        cache_size=cache_size
    )


@router.post("/scan", response_model=PHashResult)
async def scan_duplicates(
    request: ScanRequest,
    detector: DuplicateDetector = Depends(get_detector)
) -> PHashResult:
    """
    Scan for duplicate images.
    
    This endpoint scans your Immich library for visually similar images
    using perceptual hashing. It can be filtered by album, date range,
    or other criteria.
    
    **Request body:**
    - `album_id`: Optional album UUID to scan
    - `album_name`: Optional album name to scan
    - `added_after`: Only scan assets added after this date
    - `added_before`: Only scan assets added before this date
    - `hash_type`: Hash algorithm to use (phash, ahash, dhash, whash)
    - `hash_size`: Size of the hash in bits
    - `similarity_threshold`: Maximum Hamming distance (0-64)
    - `force_recompute`: Force recompute hashes even if cached
    - `page`: Page number for pagination
    - `page_size`: Items per page
    
    **Returns:**
    - `success`: Whether the scan completed successfully
    - `message`: Status message
    - `total_images`: Number of images processed
    - `total_duplicates`: Number of duplicates found
    - `processing_time`: Time taken in seconds
    - `duplicate_groups`: List of duplicate groups found
    - `errors`: List of error messages (if any)
    """
    result = await detector.scan_for_duplicates(request)
    return result


@router.post("/scan/full", response_model=PHashResult)
async def full_scan(
    background_tasks: BackgroundTasks,
    force_recompute: bool = Query(default=False, description="Force recompute all hashes"),
    threshold: int = Query(default=5, description="Similarity threshold (Hamming distance)")
) -> PHashResult:
    """
    Trigger a full scan of all assets for duplicates.
    
    This endpoint starts a background task to scan all assets in your
    Immich library for duplicates. The scan runs asynchronously and
    returns immediately with the task ID.
    
    **Query parameters:**
    - `force_recompute`: Force recompute hashes for all images
    - `threshold`: Similarity threshold (Hamming distance, default: 5)
    
    **Returns:**
    Initial scan result with task information. The full results will
    be available when the background task completes.
    """
    async def run_full_scan():
        detector = DuplicateDetector()
        request = ScanRequest(
            force_recompute=force_recompute,
            similarity_threshold=threshold
        )
        result = await detector.scan_for_duplicates(request)
        logger.info(f"Full scan completed: {result.total_images} images, {result.total_duplicates} duplicates")
        return result
    
    # Start the scan in the background
    background_tasks.add_task(run_full_scan)
    
    return PHashResult(
        success=True,
        message="Full scan started in background",
        total_images=0,
        total_duplicates=0,
        processing_time=0.0
    )


@router.get("/scan/album/{album_id}", response_model=PHashResult)
async def scan_album(
    album_id: str,
    threshold: int = Query(default=5, description="Similarity threshold"),
    force_recompute: bool = Query(default=False, description="Force recompute hashes"),
    detector: DuplicateDetector = Depends(get_detector)
) -> PHashResult:
    """
    Scan a specific album for duplicates.
    
    **Path parameters:**
    - `album_id`: Album UUID to scan
    
    **Query parameters:**
    - `threshold`: Similarity threshold (Hamming distance, default: 5)
    - `force_recompute`: Force recompute hashes
    
    **Returns:**
    Scan result for the album.
    """
    request = ScanRequest(
        album_id=album_id,
        similarity_threshold=threshold,
        force_recompute=force_recompute
    )
    return await detector.scan_for_duplicates(request)


@router.get("/scan/album-by-name/{album_name}", response_model=PHashResult)
async def scan_album_by_name(
    album_name: str,
    threshold: int = Query(default=5, description="Similarity threshold"),
    force_recompute: bool = Query(default=False, description="Force recompute hashes"),
    detector: DuplicateDetector = Depends(get_detector)
) -> PHashResult:
    """
    Scan a specific album by name for duplicates.
    
    **Path parameters:**
    - `album_name`: Album name to scan
    
    **Query parameters:**
    - `threshold`: Similarity threshold (Hamming distance, default: 5)
    - `force_recompute`: Force recompute hashes
    
    **Returns:**
    Scan result for the album.
    """
    request = ScanRequest(
        album_name=album_name,
        similarity_threshold=threshold,
        force_recompute=force_recompute
    )
    return await detector.scan_for_duplicates(request)


@router.post("/compare", response_model=DuplicatePair)
async def compare_images(
    asset_id_1: str = Query(description="First asset UUID"),
    asset_id_2: str = Query(description="Second asset UUID"),
    detector: DuplicateDetector = Depends(get_detector)
) -> DuplicatePair:
    """
    Compare two specific images for similarity.
    
    **Query parameters:**
    - `asset_id_1`: First asset UUID
    - `asset_id_2`: Second asset UUID
    
    **Returns:**
    Similarity metrics between the two images.
    """
    result = await detector.compare_images(asset_id_1, asset_id_2)
    
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Could not find or process one or both assets"
        )
    
    return result


@router.get("/asset/{asset_id}/hash", response_model=ImageHashData)
async def get_asset_hash(
    asset_id: str,
    hash_type: Optional[str] = Query(default=None, description="Hash type (phash, ahash, dhash, whash)"),
    hash_size: Optional[int] = Query(default=None, description="Hash size"),
    force_recompute: bool = Query(default=False, description="Force recompute hash"),
    phash_service: PHashService = Depends(get_phash_service),
    immich_client: ImmichClient = Depends(get_immich_client),
    cache_service: HashCacheService = Depends(get_cache)
) -> ImageHashData:
    """
    Get the hash data for a specific asset.
    
    **Path parameters:**
    - `asset_id`: Asset UUID
    
    **Query parameters:**
    - `hash_type`: Hash algorithm to use (default: phash)
    - `hash_size`: Hash size in bits (default: 8)
    - `force_recompute`: Force recompute even if cached
    
    **Returns:**
    Hash data for the asset.
    """
    config = get_config()
    
    # Use provided values or defaults
    actual_hash_type = phash_service.get_hash_type_from_string(hash_type or "phash")
    actual_hash_size = hash_size or config.hash.hash_size
    
    # Try cache first
    if not force_recompute:
        cached = await cache_service.get_hash(asset_id)
        if cached and cached.hash_type == actual_hash_type and cached.hash_size == actual_hash_size:
            return cached
    
    # Compute hash
    try:
        asset = await immich_client.get_asset(asset_id)
        image_bytes = await immich_client.get_asset_thumbnail(asset_id)
        
        hash_data = await phash_service.compute_hash_async(
            image_bytes,
            asset_id,
            hash_type=actual_hash_type,
            hash_size=actual_hash_size,
            mime_type=asset.get("mimeType"),
            file_size=asset.get("fileSize", 0),
            file_name=asset.get("fileName"),
            original_file_name=asset.get("originalFileName")
        )
        
        # Cache the result
        if hash_data:
            await cache_service.store_hash(hash_data)
        
        return hash_data
        
    except Exception as e:
        logger.error(f"Error computing hash for asset {asset_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error computing hash: {str(e)}"
        )


@router.post("/assets/hash", response_model=List[ImageHashData])
async def batch_get_hashes(
    request: AssetHashRequest,
    phash_service: PHashService = Depends(get_phash_service),
    immich_client: ImmichClient = Depends(get_immich_client),
    cache_service: HashCacheService = Depends(get_cache)
) -> List[ImageHashData]:
    """
    Get hash data for multiple assets.
    
    **Request body:**
    - `asset_ids`: List of asset UUIDs to process
    - `hash_type`: Hash algorithm to use (optional)
    - `hash_size`: Hash size (optional)
    - `force_recompute`: Force recompute (default: false)
    
    **Returns:**
    List of hash data for the requested assets.
    """
    config = get_config()
    
    actual_hash_type = phash_service.get_hash_type_from_string(
        request.hash_type or config.hash.hash_type
    )
    actual_hash_size = request.hash_size or config.hash.hash_size
    
    results = []
    
    for asset_id in request.asset_ids:
        try:
            # Try cache first
            if not request.force_recompute:
                cached = await cache_service.get_hash(asset_id)
                if cached and cached.hash_type == actual_hash_type and cached.hash_size == actual_hash_size:
                    results.append(cached)
                    continue
            
            # Compute hash
            asset = await immich_client.get_asset(asset_id)
            image_bytes = await immich_client.get_asset_thumbnail(asset_id)
            
            hash_data = await phash_service.compute_hash_async(
                image_bytes,
                asset_id,
                hash_type=actual_hash_type,
                hash_size=actual_hash_size,
                mime_type=asset.get("mimeType"),
                file_size=asset.get("fileSize", 0),
                file_name=asset.get("fileName"),
                original_file_name=asset.get("originalFileName")
            )
            
            if hash_data:
                await cache_service.store_hash(hash_data)
                results.append(hash_data)
                
        except Exception as e:
            logger.error(f"Error computing hash for asset {asset_id}: {e}")
            # Continue with other assets
    
    return results


@router.get("/asset/{asset_id}/duplicates", response_model=List[DuplicateGroup])
async def get_asset_duplicates(
    asset_id: str,
    threshold: int = Query(default=5, description="Similarity threshold"),
    detector: DuplicateDetector = Depends(get_detector)
) -> List[DuplicateGroup]:
    """
    Find all duplicate groups that contain a specific asset.
    
    **Path parameters:**
    - `asset_id`: Asset UUID
    
    **Query parameters:**
    - `threshold`: Similarity threshold (Hamming distance)
    
    **Returns:**
    List of duplicate groups containing the asset.
    """
    groups = await detector.get_duplicate_groups_for_asset(asset_id, threshold)
    return groups


@router.post("/webhook/new-asset", response_model=Optional[List[DuplicateGroup]])
async def handle_new_asset_webhook(
    asset_id: str = Query(description="Newly uploaded asset UUID"),
    detector: DuplicateDetector = Depends(get_detector)
) -> Optional[List[DuplicateGroup]]:
    """
    Webhook endpoint for new asset uploads.
    
    This endpoint should be configured as a webhook in Immich to be
    called whenever a new asset is uploaded. It will check the new
    asset for duplicates and return any found.
    
    **Query parameters:**
    - `asset_id`: The UUID of the newly uploaded asset
    
    **Returns:**
    List of duplicate groups found, or null if no duplicates.
    """
    # Wait a bit to ensure the asset is fully processed by Immich
    import asyncio
    await asyncio.sleep(2)
    
    result = await detector.check_new_asset(asset_id)
    return result


# Cache management endpoints
@router.get("/cache/size", response_model=int)
async def get_cache_size(
    cache_service: HashCacheService = Depends(get_cache)
) -> int:
    """Get the number of entries in the hash cache."""
    return await cache_service.get_cache_size()


@router.delete("/cache", response_model=Dict)
async def clear_cache(
    older_than_days: Optional[int] = Query(default=None, description="Only clear entries older than N days"),
    cache_service: HashCacheService = Depends(get_cache)
) -> Dict:
    """
    Clear the hash cache.
    
    **Query parameters:**
    - `older_than_days`: Only clear entries older than this many days
    
    **Returns:**
    - `deleted_count`: Number of entries deleted
    """
    deleted_count = await cache_service.clear_cache(older_than_days=older_than_days)
    return {"deleted_count": deleted_count}


@router.get("/cache/{asset_id}", response_model=ImageHashData)
async def get_cached_hash(
    asset_id: str,
    cache_service: HashCacheService = Depends(get_cache)
) -> ImageHashData:
    """Get cached hash data for an asset."""
    hash_data = await cache_service.get_hash(asset_id)
    
    if hash_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No cached hash found for asset {asset_id}"
        )
    
    return hash_data


@router.delete("/cache/{asset_id}", response_model=Dict)
async def delete_cached_hash(
    asset_id: str,
    cache_service: HashCacheService = Depends(get_cache)
) -> Dict:
    """Delete cached hash data for an asset."""
    deleted = await cache_service.delete_hash(asset_id)
    return {"deleted": deleted}


# Configuration endpoints
@router.get("/config", response_model=PluginConfig)
async def get_configuration() -> PluginConfig:
    """Get the current plugin configuration."""
    return get_config()
