"""
Duplicate Detector - Finds visually similar images using perceptual hashing.

This service combines the PHash service, Immich client, and cache
to efficiently find duplicate and similar images in an Immich library.
"""

import asyncio
import logging
from typing import Optional, List, Dict, Any, Tuple, Set
from datetime import datetime
from collections import defaultdict
import imagehash

from ..models.config import PluginConfig, get_config
from ..models.phash import (
    ImageHashData,
    DuplicateGroup,
    DuplicatePair,
    PHashResult,
    HashType,
    ScanRequest
)
from .phash_service import PHashService
from .immich_client import ImmichClient
from .cache_service import HashCacheService

logger = logging.getLogger(__name__)


class DuplicateDetector:
    """
    Detects duplicate and similar images in Immich.
    
    This detector:
    1. Scans assets from Immich (optionally filtered by album/date)
    2. Computes perceptual hashes for each image
    3. Compares hashes to find similar images
    4. Groups similar images into duplicate groups
    5. Returns results with similarity scores
    """
    
    def __init__(
        self,
        immich_client: Optional[ImmichClient] = None,
        phash_service: Optional[PHashService] = None,
        cache_service: Optional[HashCacheService] = None
    ):
        """Initialize the duplicate detector."""
        config = get_config()
        
        self.immich_client = immich_client or ImmichClient()
        self.phash_service = phash_service or PHashService()
        self.cache_service = cache_service or HashCacheService()
        self.config = config
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def close(self):
        """Close all services."""
        await self.immich_client.close()
        self.cache_service.close()
    
    async def scan_for_duplicates(
        self,
        request: Optional[ScanRequest] = None
    ) -> PHashResult:
        """
        Scan for duplicate images.
        
        Args:
            request: Scan request with filters and options
        
        Returns:
            PHashResult with duplicate groups and statistics
        """
        start_time = datetime.utcnow()
        request = request or ScanRequest()
        
        errors = []
        duplicate_groups = []
        processed_count = 0
        duplicate_count = 0
        
        try:
            # Get hash configuration
            hash_type = request.hash_type or self.phash_service.config.hash_type
            hash_size = request.hash_size or self.phash_service.config.hash_size
            threshold = request.similarity_threshold or self.phash_service.config.similarity_threshold
            
            # Check connection to Immich
            if not await self.immich_client.check_connection():
                raise ConnectionError("Cannot connect to Immich server")
            
            # Build the cache of asset hashes
            asset_hashes: Dict[str, ImageHashData] = {}
            
            # Determine which assets to process
            assets_to_process = []
            
            if request.album_id:
                # Process specific album
                album_assets = await self.immich_client.get_assets_in_album(request.album_id)
                assets_to_process = album_assets
            elif request.album_name:
                # Find album by name, then get its assets
                album = await self.immich_client.get_album_by_name(request.album_name)
                if album:
                    album_assets = await self.immich_client.get_assets_in_album(album["id"])
                    assets_to_process = album_assets
            else:
                # Process all assets with batch size from request or config
                batch_size = request.page_size or self.immich_client.config.batch_size
                async for asset in self.immich_client.get_all_assets(
                    added_after=request.added_after,
                    added_before=request.added_before,
                    batch_size=batch_size
                ):
                    assets_to_process.append(asset)
            
            # Process assets in batches
            batch_size = request.page_size
            total_assets = len(assets_to_process)
            
            for i in range(0, total_assets, batch_size):
                batch = assets_to_process[i:i + batch_size]
                
                # Process batch
                batch_results = await self._process_asset_batch(
                    batch,
                    hash_type=hash_type,
                    hash_size=hash_size,
                    force_recompute=request.force_recompute
                )
                
                asset_hashes.update(batch_results)
                processed_count += len(batch)
                
                logger.info(f"Processed batch {i//batch_size + 1}: {len(batch)} assets")
            
            # Find duplicate groups
            duplicate_groups = self._find_duplicate_groups(
                asset_hashes,
                threshold=threshold,
                hash_type=hash_type
            )
            
            # Calculate statistics
            duplicate_count = sum(group.total_assets for group in duplicate_groups)
            
            end_time = datetime.utcnow()
            processing_time = (end_time - start_time).total_seconds()
            
            return PHashResult(
                success=True,
                message=f"Found {len(duplicate_groups)} duplicate groups",
                total_images=processed_count,
                total_duplicates=duplicate_count,
                processing_time=processing_time,
                duplicate_groups=duplicate_groups,
                errors=errors if errors else None
            )
            
        except Exception as e:
            logger.error(f"Error scanning for duplicates: {e}")
            return PHashResult(
                success=False,
                message=f"Error: {str(e)}",
                total_images=processed_count,
                total_duplicates=duplicate_count,
                processing_time=(datetime.utcnow() - start_time).total_seconds(),
                errors=[str(e)]
            )
    
    async def _process_asset_batch(
        self,
        assets: List[Dict[str, Any]],
        hash_type: HashType,
        hash_size: int,
        force_recompute: bool = False
    ) -> Dict[str, ImageHashData]:
        """
        Process a batch of assets and compute their hashes.
        
        Args:
            assets: List of asset dictionaries from Immich
            hash_type: Hash type to use
            hash_size: Hash size
            force_recompute: Force recompute even if cached
        
        Returns:
            Dictionary mapping asset_id to ImageHashData
        """
        results = {}
        config = get_config()
        
        # Check cache first
        asset_ids = [asset["id"] for asset in assets]
        cached_hashes = await self.cache_service.get_hashes_by_asset_ids(asset_ids)
        
        # Identify which assets need processing
        assets_to_compute = []
        for asset in assets:
            asset_id = asset["id"]
            if not force_recompute and cached_hashes.get(asset_id):
                # Use cached hash
                cached = cached_hashes[asset_id]
                if cached.hash_type == hash_type and cached.hash_size == hash_size:
                    results[asset_id] = cached
                    continue
            assets_to_compute.append(asset)
        
        # Process assets that need hashing
        if assets_to_compute:
            # Download and process images
            tasks = []
            for asset in assets_to_compute:
                tasks.append(self._compute_asset_hash(
                    asset,
                    hash_type=hash_type,
                    hash_size=hash_size
                ))
            
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for result, asset in zip(batch_results, assets_to_compute):
                if isinstance(result, Exception):
                    logger.error(f"Error computing hash for {asset['id']}: {result}")
                    continue
                elif result is not None:
                    results[asset["id"]] = result
                    # Cache the result
                    await self.cache_service.store_hash(result)
        
        return results
    
    async def _compute_asset_hash(
        self,
        asset: Dict[str, Any],
        hash_type: HashType,
        hash_size: int
    ) -> Optional[ImageHashData]:
        """
        Compute hash for a single asset.
        
        Args:
            asset: Asset dictionary from Immich
            hash_type: Hash type
            hash_size: Hash size
        
        Returns:
            ImageHashData or None if image is too small
        """
        try:
            asset_id = asset["id"]
            
            # Get asset metadata
            mime_type = asset.get("mimeType", "image/unknown")
            file_size = asset.get("fileSize", 0)
            file_name = asset.get("originalFileName") or asset.get("fileName")
            original_file_name = asset.get("originalFileName")
            
            # Try to download the image
            # First try thumbnail (faster), then original if needed
            image_bytes = await self.immich_client.get_asset_thumbnail(asset_id)
            
            # If thumbnail is too small, try original
            if len(image_bytes) < 1000:  # Thumbnail is very small
                image_bytes = await self.immich_client.get_asset_file(asset_id)
            
            # Compute hash
            image_hash_data = await self.phash_service.compute_hash_async(
                image_bytes,
                asset_id,
                hash_type=hash_type,
                hash_size=hash_size,
                mime_type=mime_type,
                file_size=file_size,
                file_name=file_name,
                original_file_name=original_file_name
            )
            
            # Validate image size
            if image_hash_data.image_width < get_config().min_image_size or image_hash_data.image_height < get_config().min_image_size:
                logger.debug(f"Skipping {asset_id}: image too small ({image_hash_data.image_width}x{image_hash_data.image_height})")
                return None
            
            return image_hash_data
            
        except Exception as e:
            logger.error(f"Error computing hash for asset {asset.get('id')}: {e}")
            return None
    
    def _find_duplicate_groups(
        self,
        asset_hashes: Dict[str, ImageHashData],
        threshold: int,
        hash_type: HashType
    ) -> List[DuplicateGroup]:
        """
        Find duplicate groups from a dictionary of asset hashes.
        
        Args:
            asset_hashes: Dictionary mapping asset_id to ImageHashData
            threshold: Maximum Hamming distance for similarity
            hash_type: Hash type being used
        
        Returns:
            List of DuplicateGroup objects
        """
        duplicate_groups = []
        
        # Group assets by their hash values (exact matches)
        hash_to_assets: Dict[str, List[str]] = defaultdict(list)
        for asset_id, hash_data in asset_hashes.items():
            hash_to_assets[hash_data.hash_value].append(asset_id)
        
        # Process exact match groups
        group_id_counter = 0
        for hash_value, asset_ids in hash_to_assets.items():
            if len(asset_ids) > 1:
                # These are exact duplicates (Hamming distance = 0)
                group_id = f"group_{group_id_counter}"
                group_id_counter += 1
                
                # Find the oldest asset as representative
                # (In a real implementation, we'd get creation dates from Immich)
                representative = asset_ids[0]
                
                duplicate_groups.append(DuplicateGroup(
                    group_id=group_id,
                    asset_ids=asset_ids,
                    hash_type=hash_type,
                    average_similarity=1.0,  # Exact match
                    representative_asset_id=representative,
                    total_assets=len(asset_ids)
                ))
        
        # Find near-duplicates by comparing all pairs
        # This is O(n^2) but with a reasonable threshold, most hashes won't match
        asset_id_list = list(asset_hashes.keys())
        compared_pairs: Set[Tuple[str, str]] = set()
        
        for i, asset_id_1 in enumerate(asset_id_list):
            for asset_id_2 in asset_id_list[i+1:]:
                # Create a sorted tuple to avoid duplicate comparisons
                pair = tuple(sorted([asset_id_1, asset_id_2]))
                if pair in compared_pairs:
                    continue
                compared_pairs.add(pair)
                
                hash_data_1 = asset_hashes[asset_id_1]
                hash_data_2 = asset_hashes[asset_id_2]
                
                # Skip if they have the same hash (already processed as exact duplicates)
                if hash_data_1.hash_value == hash_data_2.hash_value:
                    continue
                
                # Compute Hamming distance
                hash1 = imagehash.hex_to_hash(hash_data_1.hash_value)
                hash2 = imagehash.hex_to_hash(hash_data_2.hash_value)
                
                hamming_distance = hash1 - hash2
                
                if hamming_distance <= threshold:
                    # These images are similar
                    # Find or create a group containing both assets
                    found_group = None
                    for group in duplicate_groups:
                        if asset_id_1 in group.asset_ids or asset_id_2 in group.asset_ids:
                            found_group = group
                            break
                    
                    if found_group:
                        # Add both assets to the group
                        for asset_id in [asset_id_1, asset_id_2]:
                            if asset_id not in found_group.asset_ids:
                                found_group.asset_ids.append(asset_id)
                        found_group.total_assets = len(found_group.asset_ids)
                    else:
                        # Create a new group
                        group_id = f"group_{group_id_counter}"
                        group_id_counter += 1
                        duplicate_groups.append(DuplicateGroup(
                            group_id=group_id,
                            asset_ids=[asset_id_1, asset_id_2],
                            hash_type=hash_type,
                            average_similarity=1.0 - (hamming_distance / (hash1.hash.size ** 2)),
                            representative_asset_id=asset_id_1,
                            total_assets=2
                        ))
        
        # Sort groups by size (largest first)
        duplicate_groups.sort(key=lambda g: g.total_assets, reverse=True)
        
        return duplicate_groups
    
    async def compare_images(
        self,
        asset_id_1: str,
        asset_id_2: str,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None
    ) -> Optional[DuplicatePair]:
        """
        Compare two specific images and return their similarity.
        
        Args:
            asset_id_1: First asset UUID
            asset_id_2: Second asset UUID
            hash_type: Hash type to use
            hash_size: Hash size to use
        
        Returns:
            DuplicatePair with similarity metrics, or None if error
        """
        try:
            hash_type = hash_type or self.phash_service.config.hash_type
            hash_size = hash_size or self.phash_service.config.hash_size
            
            # Get or compute hashes for both assets
            hash_data_1 = await self._get_asset_hash(asset_id_1, hash_type, hash_size)
            hash_data_2 = await self._get_asset_hash(asset_id_2, hash_type, hash_size)
            
            if hash_data_1 is None or hash_data_2 is None:
                return None
            
            # Compute similarity
            hash1 = imagehash.hex_to_hash(hash_data_1.hash_value)
            hash2 = imagehash.hex_to_hash(hash_data_2.hash_value)
            
            hamming_distance, similarity_score = self.phash_service.compare_hashes(hash1, hash2)
            
            return DuplicatePair(
                asset_id_1=asset_id_1,
                asset_id_2=asset_id_2,
                similarity_score=similarity_score,
                hamming_distance=hamming_distance,
                hash_type=hash_type
            )
            
        except Exception as e:
            logger.error(f"Error comparing images: {e}")
            return None
    
    async def _get_asset_hash(
        self,
        asset_id: str,
        hash_type: HashType,
        hash_size: int
    ) -> Optional[ImageHashData]:
        """Get the hash for an asset, computing if necessary."""
        # Try cache first
        cached = await self.cache_service.get_hash(asset_id)
        if cached and cached.hash_type == hash_type and cached.hash_size == hash_size:
            return cached
        
        # Need to compute
        try:
            asset = await self.immich_client.get_asset(asset_id)
            return await self._compute_asset_hash(asset, hash_type, hash_size)
        except Exception as e:
            logger.error(f"Error getting hash for {asset_id}: {e}")
            return None
    
    async def get_duplicate_groups_for_asset(
        self,
        asset_id: str,
        threshold: Optional[int] = None
    ) -> List[DuplicateGroup]:
        """
        Find all duplicate groups that contain a specific asset.
        
        Args:
            asset_id: Asset UUID to find duplicates for
            threshold: Similarity threshold
        
        Returns:
            List of DuplicateGroup objects containing the asset
        """
        threshold = threshold or self.phash_service.config.similarity_threshold
        
        # Get the hash for this asset
        hash_data = await self._get_asset_hash(
            asset_id,
            self.phash_service.config.hash_type,
            self.phash_service.config.hash_size
        )
        
        if hash_data is None:
            return []
        
        # Scan all assets and find groups containing this one
        request = ScanRequest(similarity_threshold=threshold)
        result = await self.scan_for_duplicates(request)
        
        if result.duplicate_groups:
            return [
                group for group in result.duplicate_groups
                if asset_id in group.asset_ids
            ]
        
        return []
    
    async def check_new_asset(
        self,
        asset_id: str
    ) -> Optional[List[DuplicateGroup]]:
        """
        Check a newly uploaded asset for duplicates.
        
        This can be called via a webhook when a new asset is uploaded.
        
        Args:
            asset_id: The newly uploaded asset UUID
        
        Returns:
            List of duplicate groups found, or None if no duplicates
        """
        # Get the hash for the new asset
        hash_data = await self._get_asset_hash(
            asset_id,
            self.phash_service.config.hash_type,
            self.phash_service.config.hash_size
        )
        
        if hash_data is None:
            return None
        
        # Find all assets with similar hashes
        threshold = self.phash_service.config.similarity_threshold
        hash_obj = imagehash.hex_to_hash(hash_data.hash_value)
        
        # Get all cached hashes
        all_cached = await self.cache_service.get_all_hashes(
            hash_type=self.phash_service.config.hash_type
        )
        
        # Find similar assets
        similar_assets: List[str] = []
        for cached in all_cached:
            if cached.asset_id == asset_id:
                continue
            
            cached_hash = imagehash.hex_to_hash(cached.hash_value)
            hamming_distance = hash_obj - cached_hash
            
            if hamming_distance <= threshold:
                similar_assets.append(cached.asset_id)
        
        if similar_assets:
            # Create a group with the new asset and all similar ones
            group = DuplicateGroup(
                group_id=f"new_{asset_id}",
                asset_ids=[asset_id] + similar_assets,
                hash_type=self.phash_service.config.hash_type,
                average_similarity=0.9,  # Approximate
                representative_asset_id=asset_id,
                total_assets=len(similar_assets) + 1
            )
            return [group]
        
        return None
