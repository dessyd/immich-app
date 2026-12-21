"""Immich API client for the pHash plugin."""

import httpx
import logging
from typing import Optional, List, Dict, Any, AsyncIterator
from datetime import datetime
from pathlib import Path
import os
import asyncio

from ..models.config import ImmichConfig, get_config
from ..models.phash import ImageHashData, HashType

logger = logging.getLogger(__name__)


class ImmichClient:
    """
    Client for interacting with the Immich API.
    
    This client provides methods to:
    - Fetch assets (with pagination)
    - Get asset details and thumbnails
    - Download asset files
    - Search for assets
    """
    
    def __init__(self, config: Optional[ImmichConfig] = None):
        """Initialize the Immich client."""
        self.config = config or get_config().immich
        self._client: Optional[httpx.AsyncClient] = None
        self._semaphore = asyncio.Semaphore(self.config.max_concurrent)
        
    @property
    def client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.config.server_url,
                headers={"x-api-key": self.config.api_key},
                timeout=self.config.timeout
            )
        return self._client
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()
    
    async def close(self):
        """Close the client connection."""
        if self._client:
            await self._client.aclose()
            self._client = None
    
    async def _make_request(
        self,
        method: str,
        path: str,
        **kwargs
    ) -> httpx.Response:
        """Make an HTTP request with rate limiting."""
        async with self._semaphore:
            try:
                response = await self.client.request(method, path, **kwargs)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as e:
                logger.error(f"Immich API error: {e.response.status_code} - {e.response.text}")
                raise
            except httpx.TimeoutException as e:
                logger.error(f"Immich API timeout: {e}")
                raise
            except Exception as e:
                logger.error(f"Immich API request failed: {e}")
                raise
    
    async def get_asset(self, asset_id: str) -> Dict[str, Any]:
        """Get a single asset by ID."""
        response = await self._make_request("GET", f"/api/assets/{asset_id}")
        return response.json()
    
    async def get_assets(
        self,
        page: int = 1,
        page_size: int = 100,
        album_id: Optional[str] = None,
        added_after: Optional[datetime] = None,
        added_before: Optional[datetime] = None,
        is_trashed: bool = False
    ) -> Dict[str, Any]:
        """
        Get a paginated list of assets.
        
        Args:
            page: Page number (1-indexed)
            page_size: Number of items per page
            album_id: Filter by album ID
            added_after: Only assets added after this date
            added_before: Only assets added before this date
            is_trashed: Include trashed assets
        
        Returns:
            JSON response with assets and pagination info
        """
        payload = {
            "page": page,
            "size": page_size,
        }
        
        # Add date filters if provided
        if added_after:
            payload["addedAfter"] = added_after.isoformat()
        if added_before:
            payload["addedBefore"] = added_before.isoformat()
        
        # For v4 compatibility, use POST /api/search/metadata
        # which returns: {"assets": {"count": N, "items": [...]}, "nextPage": "2", ...}
        response = await self._make_request("POST", "/api/search/metadata", json=payload)
        data = response.json()
        
        # Extract items and count from the API response
        items = data.get("assets", {}).get("items", [])
        count = data.get("assets", {}).get("count", len(items))
        next_page = data.get("nextPage")
        
        # Store nextPage in the result so get_all_assets can use it
        return {
            "assets": items,
            "totalPages": 9999,  # Large number to force pagination via nextPage
            "totalCount": count,
            "nextPage": next_page
        }
    
    async def get_all_assets(
        self,
        album_id: Optional[str] = None,
        added_after: Optional[datetime] = None,
        added_before: Optional[datetime] = None,
        batch_size: Optional[int] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Iterate through all assets with pagination.
        
        Args:
            album_id: Filter by album ID
            added_after: Only assets added after this date
            added_before: Only assets added before this date
            batch_size: Number of assets per page (default from config)
        
        Yields:
            Individual asset dictionaries
        """
        page_size = batch_size or self.config.batch_size
        page = 1
        
        while True:
            try:
                result = await self.get_assets(
                    page=page,
                    page_size=page_size,
                    album_id=album_id,
                    added_after=added_after,
                    added_before=added_before
                )
                
                assets = result.get("assets", [])
                if not assets:
                    break
                
                for asset in assets:
                    yield asset
                
                # Check if there are more pages
                # If we got fewer items than requested, this is the last page
                if len(assets) < page_size:
                    break
                
                # Also check nextPage if available
                next_page = result.get("nextPage")
                if next_page is None or next_page == "" or next_page == str(page):
                    # No explicit nextPage, but try next page anyway if we got a full batch
                    page += 1
                else:
                    page = int(next_page)
                
            except Exception as e:
                logger.error(f"Error fetching page {page}: {e}")
                break
    
    async def get_asset_thumbnail(
        self,
        asset_id: str,
        format: str = "JPEG",
        quality: int = 90
    ) -> bytes:
        """
        Download an asset thumbnail.
        
        Args:
            asset_id: Asset UUID
            format: Image format (JPEG, PNG, WEBP)
            quality: Quality for JPEG (1-100)
        
        Returns:
            Image bytes
        """
        response = await self._make_request(
            "GET",
            f"/api/assets/{asset_id}/thumbnail",
            params={"format": format, "quality": quality}
        )
        return response.content
    
    async def get_asset_file(self, asset_id: str) -> bytes:
        """
        Download the original asset file.
        
        Args:
            asset_id: Asset UUID
        
        Returns:
            File bytes
        """
        response = await self._make_request("GET", f"/api/assets/{asset_id}/download")
        return response.content
    
    async def get_album_by_name(self, album_name: str) -> Optional[Dict[str, Any]]:
        """Get an album by its name."""
        try:
            response = await self._make_request(
                "GET",
                "/api/albums",
                params={"albumName": album_name}
            )
            albums = response.json().get("albums", [])
            return albums[0] if albums else None
        except Exception:
            return None
    
    async def get_album(self, album_id: str) -> Dict[str, Any]:
        """Get an album by its ID."""
        response = await self._make_request("GET", f"/api/albums/{album_id}")
        return response.json()
    
    async def search_assets(
        self,
        query: str,
        page: int = 1,
        page_size: int = 100
    ) -> Dict[str, Any]:
        """Search for assets."""
        response = await self._make_request(
            "GET",
            "/api/search/assets",
            params={"q": query, "page": page, "size": page_size}
        )
        return response.json()
    
    async def get_asset_metadata(self, asset_id: str) -> Dict[str, Any]:
        """Get metadata for an asset."""
        response = await self._make_request("GET", f"/api/assets/{asset_id}/metadata")
        return response.json()
    
    async def get_asset_statistics(self) -> Dict[str, Any]:
        """Get statistics about assets in Immich."""
        response = await self._make_request("GET", "/api/assets/statistics")
        return response.json()
    
    async def check_connection(self) -> bool:
        """Check if the Immich server is reachable."""
        try:
            # Try /api/users/me first (works in v4)
            response = await self._make_request("GET", "/api/users/me")
            return response.status_code == 200
        except Exception:
            try:
                # Fallback to /api/ping (for older versions)
                response = await self._make_request("GET", "/api/ping")
                return response.status_code == 200
            except Exception:
                return False
    
    async def get_server_version(self) -> Optional[str]:
        """Get the Immich server version."""
        try:
            # Try the server info endpoint
            response = await self._make_request("GET", "/api/server/info")
            return response.json().get("version")
        except Exception:
            return None
    
    async def get_server_info(self) -> Dict[str, Any]:
        """Get information about the Immich server."""
        try:
            response = await self._make_request("GET", "/api/server/info")
            return response.json()
        except Exception:
            return {}
    
    async def download_asset_to_file(
        self,
        asset_id: str,
        output_path: Path,
        use_thumbnail: bool = False
    ) -> Path:
        """
        Download an asset to a file.
        
        Args:
            asset_id: Asset UUID
            output_path: Where to save the file
            use_thumbnail: Download thumbnail instead of original
        
        Returns:
            Path to the downloaded file
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if use_thumbnail:
            content = await self.get_asset_thumbnail(asset_id)
        else:
            content = await self.get_asset_file(asset_id)
        
        output_path.write_bytes(content)
        return output_path
    
    async def get_assets_in_album(self, album_id: str) -> List[Dict[str, Any]]:
        """Get all assets in a specific album."""
        assets = []
        async for asset in self.get_all_assets(album_id=album_id):
            assets.append(asset)
        return assets
