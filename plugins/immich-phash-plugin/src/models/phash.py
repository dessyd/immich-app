"""Models for pHash computation and results."""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class HashType(str, Enum):
    """Supported hash algorithms."""
    PHASH = "phash"
    AHASH = "ahash"
    DHASH = "dhash"
    WHASH = "whash"


class ImageHashData(BaseModel):
    """Stores hash data for a single image."""
    
    asset_id: str = Field(description="Immich asset UUID")
    hash_value: str = Field(description="Computed hash value (hex)")
    hash_type: HashType = Field(description="Type of hash algorithm used")
    hash_size: int = Field(description="Size of the hash in bits")
    image_width: int = Field(description="Width of the image in pixels")
    image_height: int = Field(description="Height of the image in pixels")
    file_size: int = Field(description="File size in bytes")
    mime_type: str = Field(description="MIME type of the image")
    computed_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the hash was computed"
    )
    
    # Optional: metadata from Immich
    file_name: Optional[str] = None
    original_file_name: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "asset_id": "aaa-bbb-ccc",
                "hash_value": "1a2b3c4d5e6f7890",
                "hash_type": "phash",
                "hash_size": 8,
                "image_width": 1920,
                "image_height": 1080,
                "file_size": 204800,
                "mime_type": "image/jpeg"
            }
        }


class DuplicatePair(BaseModel):
    """A pair of similar images."""
    
    asset_id_1: str = Field(description="First asset UUID")
    asset_id_2: str = Field(description="Second asset UUID")
    similarity_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Similarity score (0=identical, 1=very different)"
    )
    hamming_distance: int = Field(
        ge=0,
        description="Hamming distance between hashes"
    )
    hash_type: HashType = Field(description="Hash type used for comparison")
    
    class Config:
        json_schema_extra = {
            "example": {
                "asset_id_1": "aaa-bbb-ccc",
                "asset_id_2": "ddd-eee-fff",
                "similarity_score": 0.85,
                "hamming_distance": 2,
                "hash_type": "phash"
            }
        }


class DuplicateGroup(BaseModel):
    """A group of similar images."""
    
    group_id: str = Field(description="Unique identifier for this duplicate group")
    asset_ids: List[str] = Field(description="List of asset UUIDs in this group")
    hash_type: HashType = Field(description="Hash type used for grouping")
    average_similarity: float = Field(
        ge=0.0,
        le=1.0,
        description="Average similarity within the group"
    )
    representative_asset_id: str = Field(
        description="Representative asset ID for this group (usually the oldest)"
    )
    total_assets: int = Field(description="Total number of assets in this group")
    
    class Config:
        json_schema_extra = {
            "example": {
                "group_id": "group_001",
                "asset_ids": ["aaa", "bbb", "ccc"],
                "hash_type": "phash",
                "average_similarity": 0.95,
                "representative_asset_id": "aaa",
                "total_assets": 3
            }
        }


class PHashResult(BaseModel):
    """Result of a pHash operation."""
    
    success: bool = Field(description="Whether the operation succeeded")
    message: Optional[str] = Field(default=None, description="Status message")
    
    # For single image hash
    hash_data: Optional[ImageHashData] = Field(
        default=None,
        description="Hash data for a single image"
    )
    
    # For duplicate detection
    duplicate_groups: Optional[List[DuplicateGroup]] = Field(
        default=None,
        description="List of duplicate groups found"
    )
    
    # For comparison
    duplicate_pairs: Optional[List[DuplicatePair]] = Field(
        default=None,
        description="List of similar image pairs"
    )
    
    # Statistics
    total_images: int = Field(default=0, description="Total images processed")
    total_duplicates: int = Field(default=0, description="Total duplicates found")
    processing_time: float = Field(default=0.0, description="Processing time in seconds")
    
    # Errors
    errors: Optional[List[str]] = Field(
        default=None,
        description="List of error messages"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Found 5 duplicate groups",
                "total_images": 1000,
                "total_duplicates": 15,
                "processing_time": 25.5
            }
        }


class HealthStatus(BaseModel):
    """Health check response."""
    
    status: str = Field(description="Health status (healthy, degraded, unhealthy)")
    version: str = Field(description="Plugin version")
    immich_connected: bool = Field(description="Whether Immich server is reachable")
    immich_version: Optional[str] = Field(default=None, description="Immich server version")
    cache_size: int = Field(default=0, description="Number of cached hashes")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "immich_connected": True,
                "immich_version": "v1.100.0",
                "cache_size": 5000
            }
        }


class ScanRequest(BaseModel):
    """Request to scan for duplicates."""
    
    # Filter by album
    album_id: Optional[str] = Field(default=None, description="Album UUID to scan")
    album_name: Optional[str] = Field(default=None, description="Album name to scan")
    
    # Filter by date
    added_after: Optional[datetime] = Field(
        default=None,
        description="Only scan assets added after this date"
    )
    added_before: Optional[datetime] = Field(
        default=None,
        description="Only scan assets added before this date"
    )
    
    # Hash configuration (override defaults)
    hash_type: Optional[HashType] = Field(default=None, description="Hash type to use")
    hash_size: Optional[int] = Field(default=None, description="Hash size")
    similarity_threshold: Optional[int] = Field(
        default=None,
        description="Similarity threshold (Hamming distance)"
    )
    
    # Processing options
    force_recompute: bool = Field(
        default=False,
        description="Force recompute hashes for all images"
    )
    
    # Pagination
    page: int = Field(default=1, ge=1, description="Page number")
    page_size: int = Field(default=1000, ge=1, le=5000, description="Items per page")


class AssetHashRequest(BaseModel):
    """Request to compute hash for specific assets."""
    
    asset_ids: List[str] = Field(
        description="List of asset UUIDs to process"
    )
    
    hash_type: Optional[HashType] = Field(default=None, description="Hash type to use")
    hash_size: Optional[int] = Field(default=None, description="Hash size")
    force_recompute: bool = Field(
        default=False,
        description="Force recompute even if cached"
    )
