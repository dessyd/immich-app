"""
PHash Service - Computes perceptual hashes for images.

This service uses the imagehash library to compute various types of
perceptual hashes (pHash, aHash, dHash, wHash) for image comparison.
"""

import imagehash
from PIL import Image
import io
import logging
from typing import Optional, Tuple, List, Dict
from pathlib import Path
import asyncio
import tempfile

from ..models.config import PluginConfig, HashConfig, get_config
from ..models.phash import ImageHashData, HashType

logger = logging.getLogger(__name__)


class PHashService:
    """
    Service for computing perceptual hashes.
    
    Supports:
    - pHash (Perceptual Hash): Good for detecting similar images with different sizes/compression
    - aHash (Average Hash): Fast, good for detecting similar images
    - dHash (Difference Hash): Simple, works well for cropped images
    - wHash (Wavelet Hash): More advanced, better for various image modifications
    """
    
    def __init__(self, config: Optional[HashConfig] = None):
        """Initialize the pHash service."""
        plugin_config = get_config()
        self.config = config or plugin_config.hash
        self._hash_functions = {
            HashType.PHASH: imagehash.phash,
            HashType.AHASH: imagehash.average_hash,
            HashType.DHASH: imagehash.dhash,
            HashType.WHASH: imagehash.whash
        }
    
    def _get_hash_function(self, hash_type: Optional[HashType] = None) -> callable:
        """Get the hash function for the specified type."""
        actual_type = hash_type or self.config.hash_type
        return self._hash_functions.get(actual_type, imagehash.phash)
    
    def compute_hash(
        self,
        image: Image.Image,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None
    ) -> imagehash.ImageHash:
        """
        Compute the hash for an image.
        
        Args:
            image: PIL Image object
            hash_type: Type of hash to compute
            hash_size: Size of the hash (default from config)
        
        Returns:
            imagehash.ImageHash object
        """
        size = hash_size or self.config.hash_size
        hash_func = self._get_hash_function(hash_type)
        return hash_func(image, hash_size=size)
    
    def compute_hash_from_bytes(
        self,
        image_bytes: bytes,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None
    ) -> imagehash.ImageHash:
        """
        Compute hash from image bytes.
        
        Args:
            image_bytes: Raw image bytes
            hash_type: Type of hash to compute
            hash_size: Size of the hash
        
        Returns:
            imagehash.ImageHash object
        """
        image = Image.open(io.BytesIO(image_bytes))
        return self.compute_hash(image, hash_type, hash_size)
    
    def compute_hash_from_file(
        self,
        file_path: Path,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None
    ) -> imagehash.ImageHash:
        """
        Compute hash from an image file.
        
        Args:
            file_path: Path to the image file
            hash_type: Type of hash to compute
            hash_size: Size of the hash
        
        Returns:
            imagehash.ImageHash object
        """
        image = Image.open(file_path)
        return self.compute_hash(image, hash_type, hash_size)
    
    def compare_hashes(
        self,
        hash1: imagehash.ImageHash,
        hash2: imagehash.ImageHash
    ) -> Tuple[int, float]:
        """
        Compare two hashes and return similarity metrics.
        
        Args:
            hash1: First hash
            hash2: Second hash
        
        Returns:
            Tuple of (hamming_distance, similarity_score)
            - hamming_distance: Number of differing bits (0 = identical)
            - similarity_score: Score from 0 (identical) to 1 (very different)
        """
        hamming_distance = hash1 - hash2
        
        # Normalize to 0-1 range based on hash size
        max_distance = hash1.hash.size * hash1.hash.size
        similarity_score = hamming_distance / max_distance if max_distance > 0 else 0.0
        
        return hamming_distance, similarity_score
    
    def are_similar(
        self,
        hash1: imagehash.ImageHash,
        hash2: imagehash.ImageHash,
        threshold: Optional[int] = None
    ) -> bool:
        """
        Check if two hashes are similar based on the threshold.
        
        Args:
            hash1: First hash
            hash2: Second hash
            threshold: Maximum Hamming distance (default from config)
        
        Returns:
            True if the images are considered similar
        """
        hamming_distance, _ = self.compare_hashes(hash1, hash2)
        actual_threshold = threshold or self.config.similarity_threshold
        return hamming_distance <= actual_threshold
    
    def compute_image_hash_data(
        self,
        image: Image.Image,
        asset_id: str,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None,
        file_name: Optional[str] = None,
        original_file_name: Optional[str] = None,
        mime_type: Optional[str] = None,
        file_size: int = 0
    ) -> ImageHashData:
        """
        Compute hash data for an image with metadata.
        
        Args:
            image: PIL Image object
            asset_id: Immich asset UUID
            hash_type: Type of hash
            hash_size: Size of hash
            file_name: Current file name
            original_file_name: Original file name
            mime_type: MIME type
            file_size: File size in bytes
        
        Returns:
            ImageHashData object
        """
        hash_obj = self.compute_hash(image, hash_type, hash_size)
        
        return ImageHashData(
            asset_id=asset_id,
            hash_value=str(hash_obj),
            hash_type=hash_type or self.config.hash_type,
            hash_size=hash_size or self.config.hash_size,
            image_width=image.width,
            image_height=image.height,
            file_size=file_size,
            mime_type=mime_type or "image/unknown",
            file_name=file_name,
            original_file_name=original_file_name
        )
    
    def resize_image_for_hashing(
        self,
        image: Image.Image,
        max_size: int = 2000
    ) -> Image.Image:
        """
        Resize an image for more efficient hashing.
        
        Args:
            image: PIL Image to resize
            max_size: Maximum dimension (width or height)
        
        Returns:
            Resized image
        """
        if max(image.width, image.height) > max_size:
            # Calculate ratio
            ratio = max_size / max(image.width, image.height)
            new_width = int(image.width * ratio)
            new_height = int(image.height * ratio)
            return image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        return image
    
    async def compute_hash_async(
        self,
        image_bytes: bytes,
        asset_id: str,
        hash_type: Optional[HashType] = None,
        hash_size: Optional[int] = None,
        **kwargs
    ) -> ImageHashData:
        """
        Asynchronously compute hash for image bytes.
        
        This method can be used with asyncio.gather for parallel processing.
        
        Args:
            image_bytes: Raw image bytes
            asset_id: Asset UUID
            hash_type: Hash type
            hash_size: Hash size
            **kwargs: Additional metadata for ImageHashData
        
        Returns:
            ImageHashData object
        """
        loop = asyncio.get_event_loop()
        
        # Use a thread pool for CPU-bound image processing
        def sync_compute():
            image = Image.open(io.BytesIO(image_bytes))
            return self.compute_image_hash_data(
                image, asset_id, hash_type, hash_size, **kwargs
            )
        
        return await loop.run_in_executor(None, sync_compute)
    
    def get_hash_type_from_string(self, hash_type_str: str) -> HashType:
        """Convert a string to HashType enum."""
        type_map = {
            "phash": HashType.PHASH,
            "ahash": HashType.AHASH,
            "dhash": HashType.DHASH,
            "whash": HashType.WHASH
        }
        return type_map.get(hash_type_str.lower(), HashType.PHASH)
    
    def validate_image_size(self, image: Image.Image) -> bool:
        """Check if an image meets minimum size requirements."""
        config = get_config()
        min_size = config.min_image_size
        return image.width >= min_size and image.height >= min_size
