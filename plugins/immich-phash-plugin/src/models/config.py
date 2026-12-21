"""Configuration models for the pHash plugin."""

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional, Literal
import logging


class HashConfig(BaseSettings):
    """Configuration for hash computation."""
    
    model_config = SettingsConfigDict(env_prefix="PHASH_")
    
    # Hash algorithm to use
    hash_type: Literal["phash", "ahash", "dhash", "whash"] = Field(
        default="phash",
        description="Type of perceptual hash algorithm"
    )
    
    # Size of the hash (bits)
    hash_size: int = Field(
        default=8,
        ge=4,
        le=16,
        description="Size of the hash in bits (8-16 recommended)"
    )
    
    # Threshold for considering images similar (0-64 for hash_size=8)
    similarity_threshold: int = Field(
        default=5,
        ge=0,
        le=64,
        description="Maximum Hamming distance to consider images similar"
    )
    
    @field_validator('similarity_threshold')
    @classmethod
    def validate_threshold(cls, v: int) -> int:
        """Validate that threshold is appropriate for hash size."""
        # This will be validated against hash_size in the service
        return v


class ImmichConfig(BaseSettings):
    """Immich server configuration."""
    
    model_config = SettingsConfigDict(env_prefix="IMMICH_")
    
    server_url: str = Field(
        default="http://localhost:2283",
        description="Base URL of the Immich server"
    )
    
    api_key: str = Field(
        default="",
        description="Immich API key for authentication"
    )
    
    # API timeout in seconds
    timeout: int = Field(
        default=30,
        ge=5,
        le=300,
        description="HTTP timeout for API calls"
    )
    
    # Batch size for processing assets
    batch_size: int = Field(
        default=1000,
        ge=10,
        le=5000,
        description="Number of assets to process in each batch"
    )
    
    # Maximum concurrent requests
    max_concurrent: int = Field(
        default=4,
        ge=1,
        le=20,
        description="Maximum concurrent API requests"
    )


class PluginConfig(BaseSettings):
    """Main plugin configuration."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )
    
    # Plugin version
    __version__: str = "1.0.0"
    
    # Plugin settings
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR)"
    )
    
    # Data directory for caching hashes
    data_dir: str = Field(
        default="./data",
        description="Directory to store hash cache and temporary files"
    )
    
    # Whether to use cache
    use_cache: bool = Field(
        default=True,
        description="Enable caching of computed hashes"
    )
    
    # Minimum image size to process (in pixels)
    min_image_size: int = Field(
        default=100,
        ge=10,
        description="Minimum dimension (width or height) to process an image"
    )
    
    # Immich configuration
    immich: ImmichConfig = Field(
        default_factory=ImmichConfig,
        description="Immich server configuration"
    )
    
    # Hash configuration
    hash: HashConfig = Field(
        default_factory=HashConfig,
        description="Hash algorithm configuration"
    )
    
    def setup_logging(self) -> None:
        """Configure logging based on settings."""
        level = getattr(logging, self.log_level.upper(), logging.INFO)
        logging.basicConfig(
            level=level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
    
    @classmethod
    def from_env(cls) -> "PluginConfig":
        """Load configuration from environment variables and .env file."""
        return cls()


# Global config instance
config: Optional[PluginConfig] = None


def get_config() -> PluginConfig:
    """Get or create the global configuration instance."""
    global config
    if config is None:
        config = PluginConfig.from_env()
    return config
