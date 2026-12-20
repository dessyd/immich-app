"""
Hash Cache Service - Caches computed hashes to avoid reprocessing.

This service provides persistent caching of computed hashes using
SQLite for fast lookups and updates.
"""

import sqlite3
import asyncio
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import json
import logging

from ..models.config import PluginConfig, get_config
from ..models.phash import ImageHashData, HashType

logger = logging.getLogger(__name__)


class HashCacheService:
    """
    Service for caching image hashes.
    
    Uses SQLite for persistent storage of hash data.
    Supports:
    - Storing and retrieving hash data by asset ID
    - Querying by hash value to find similar images
    - Batch operations
    - Cache invalidation
    """
    
    def __init__(self, db_path: Optional[Path] = None):
        """Initialize the cache service."""
        config = get_config()
        
        if db_path is None:
            data_dir = Path(config.data_dir)
            data_dir.mkdir(parents=True, exist_ok=True)
            db_path = data_dir / "phash_cache.db"
        
        self.db_path = db_path
        self._connection: Optional[sqlite3.Connection] = None
        self._lock = asyncio.Lock()
        
        # Initialize the database
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize the SQLite database with required tables."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Hash data table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS image_hashes (
                    asset_id TEXT PRIMARY KEY,
                    hash_value TEXT NOT NULL,
                    hash_type TEXT NOT NULL,
                    hash_size INTEGER NOT NULL,
                    image_width INTEGER,
                    image_height INTEGER,
                    file_size INTEGER,
                    mime_type TEXT,
                    file_name TEXT,
                    original_file_name TEXT,
                    computed_at TEXT NOT NULL,
                    metadata TEXT
                )
            """)
            
            # Indexes for faster lookups
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_hash_value 
                ON image_hashes (hash_value)
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_hash_type 
                ON image_hashes (hash_type)
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_computed_at 
                ON image_hashes (computed_at)
            """)
            
            # Statistics table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cache_stats (
                    stat_name TEXT PRIMARY KEY,
                    stat_value INTEGER NOT NULL
                )
            """)
            
            conn.commit()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get a database connection."""
        if self._connection is None:
            self._connection = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False
            )
            self._connection.row_factory = sqlite3.Row
        return self._connection
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    def close(self):
        """Close the database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None
    
    def _execute_query(
        self,
        query: str,
        params: tuple = (),
        fetch: bool = False
    ) -> Any:
        """Execute a database query."""
        async def async_exec():
            async with self._lock:
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute(query, params)
                    
                    if fetch:
                        return cursor.fetchall()
                    else:
                        conn.commit()
                        return None
        
        return asyncio.run(async_exec())
    
    async def store_hash(
        self,
        hash_data: ImageHashData
    ) -> None:
        """Store hash data in the cache."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO image_hashes (
                        asset_id, hash_value, hash_type, hash_size,
                        image_width, image_height, file_size, mime_type,
                        file_name, original_file_name, computed_at, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    hash_data.asset_id,
                    hash_data.hash_value,
                    hash_data.hash_type.value,
                    hash_data.hash_size,
                    hash_data.image_width,
                    hash_data.image_height,
                    hash_data.file_size,
                    hash_data.mime_type,
                    hash_data.file_name,
                    hash_data.original_file_name,
                    hash_data.computed_at.isoformat(),
                    json.dumps({})  # Reserved for future use
                ))
                conn.commit()
                
                # Update cache size stat
                cursor.execute("""
                    INSERT OR REPLACE INTO cache_stats (stat_name, stat_value) 
                    VALUES ('total_entries', (SELECT COUNT(*) FROM image_hashes))
                """)
                conn.commit()
    
    async def get_hash(
        self,
        asset_id: str
    ) -> Optional[ImageHashData]:
        """Retrieve hash data for an asset."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM image_hashes WHERE asset_id = ?
                """, (asset_id,))
                
                row = cursor.fetchone()
                if row:
                    return ImageHashData(
                        asset_id=row['asset_id'],
                        hash_value=row['hash_value'],
                        hash_type=HashType(row['hash_type']),
                        hash_size=row['hash_size'],
                        image_width=row['image_width'],
                        image_height=row['image_height'],
                        file_size=row['file_size'],
                        mime_type=row['mime_type'],
                        file_name=row['file_name'],
                        original_file_name=row['original_file_name'],
                        computed_at=datetime.fromisoformat(row['computed_at'])
                    )
                return None
    
    async def get_hashes_by_value(
        self,
        hash_value: str,
        hash_type: Optional[HashType] = None
    ) -> List[ImageHashData]:
        """Get all assets with a specific hash value."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                if hash_type:
                    cursor.execute("""
                        SELECT * FROM image_hashes 
                        WHERE hash_value = ? AND hash_type = ?
                    """, (hash_value, hash_type.value))
                else:
                    cursor.execute("""
                        SELECT * FROM image_hashes 
                        WHERE hash_value = ?
                    """, (hash_value,))
                
                rows = cursor.fetchall()
                return [
                    ImageHashData(
                        asset_id=row['asset_id'],
                        hash_value=row['hash_value'],
                        hash_type=HashType(row['hash_type']),
                        hash_size=row['hash_size'],
                        image_width=row['image_width'],
                        image_height=row['image_height'],
                        file_size=row['file_size'],
                        mime_type=row['mime_type'],
                        file_name=row['file_name'],
                        original_file_name=row['original_file_name'],
                        computed_at=datetime.fromisoformat(row['computed_at'])
                    )
                    for row in rows
                ]
    
    async def get_all_hashes(
        self,
        hash_type: Optional[HashType] = None,
        limit: Optional[int] = None
    ) -> List[ImageHashData]:
        """Get all hash entries from the cache."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                query = "SELECT * FROM image_hashes"
                params = []
                
                if hash_type:
                    query += " WHERE hash_type = ?"
                    params.append(hash_type.value)
                
                if limit:
                    query += " LIMIT ?"
                    params.append(limit)
                
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall()
                
                return [
                    ImageHashData(
                        asset_id=row['asset_id'],
                        hash_value=row['hash_value'],
                        hash_type=HashType(row['hash_type']),
                        hash_size=row['hash_size'],
                        image_width=row['image_width'],
                        image_height=row['image_height'],
                        file_size=row['file_size'],
                        mime_type=row['mime_type'],
                        file_name=row['file_name'],
                        original_file_name=row['original_file_name'],
                        computed_at=datetime.fromisoformat(row['computed_at'])
                    )
                    for row in rows
                ]
    
    async def delete_hash(self, asset_id: str) -> bool:
        """Delete a hash entry from the cache."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    DELETE FROM image_hashes WHERE asset_id = ?
                """, (asset_id,))
                conn.commit()
                return cursor.rowcount > 0
    
    async def clear_cache(
        self,
        hash_type: Optional[HashType] = None,
        older_than_days: Optional[int] = None
    ) -> int:
        """
        Clear the cache.
        
        Args:
            hash_type: Only clear hashes of this type
            older_than_days: Only clear hashes older than N days
        
        Returns:
            Number of entries deleted
        """
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                query = "DELETE FROM image_hashes"
                params = []
                
                conditions = []
                if hash_type:
                    conditions.append("hash_type = ?")
                    params.append(hash_type.value)
                
                if older_than_days:
                    cutoff = datetime.utcnow() - timedelta(days=older_than_days)
                    conditions.append("computed_at < ?")
                    params.append(cutoff.isoformat())
                
                if conditions:
                    query += " WHERE " + " AND ".join(conditions)
                
                cursor.execute(query, tuple(params))
                conn.commit()
                return cursor.rowcount
    
    async def get_cache_size(self) -> int:
        """Get the number of entries in the cache."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) as count FROM image_hashes")
                row = cursor.fetchone()
                return row['count'] if row else 0
    
    async def batch_store_hashes(
        self,
        hash_data_list: List[ImageHashData]
    ) -> int:
        """Store multiple hash entries in a batch."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                inserted = 0
                for hash_data in hash_data_list:
                    cursor.execute("""
                        INSERT OR REPLACE INTO image_hashes (
                            asset_id, hash_value, hash_type, hash_size,
                            image_width, image_height, file_size, mime_type,
                            file_name, original_file_name, computed_at, metadata
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        hash_data.asset_id,
                        hash_data.hash_value,
                        hash_data.hash_type.value,
                        hash_data.hash_size,
                        hash_data.image_width,
                        hash_data.image_height,
                        hash_data.file_size,
                        hash_data.mime_type,
                        hash_data.file_name,
                        hash_data.original_file_name,
                        hash_data.computed_at.isoformat(),
                        json.dumps({})
                    ))
                    inserted += cursor.rowcount
                
                conn.commit()
                return inserted
    
    async def get_hashes_by_asset_ids(
        self,
        asset_ids: List[str]
    ) -> Dict[str, Optional[ImageHashData]]:
        """Get hash data for multiple asset IDs."""
        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                placeholders = ",".join(["?"] * len(asset_ids))
                cursor.execute(f"""
                    SELECT * FROM image_hashes WHERE asset_id IN ({placeholders})
                """, tuple(asset_ids))
                
                rows = cursor.fetchall()
                result = {}
                
                for row in rows:
                    hash_data = ImageHashData(
                        asset_id=row['asset_id'],
                        hash_value=row['hash_value'],
                        hash_type=HashType(row['hash_type']),
                        hash_size=row['hash_size'],
                        image_width=row['image_width'],
                        image_height=row['image_height'],
                        file_size=row['file_size'],
                        mime_type=row['mime_type'],
                        file_name=row['file_name'],
                        original_file_name=row['original_file_name'],
                        computed_at=datetime.fromisoformat(row['computed_at'])
                    )
                    result[row['asset_id']] = hash_data
                
                # Set None for asset IDs not found
                for asset_id in asset_ids:
                    if asset_id not in result:
                        result[asset_id] = None
                
                return result
