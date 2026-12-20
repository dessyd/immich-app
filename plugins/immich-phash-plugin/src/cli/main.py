"""
CLI for the Immich pHash Plugin.

Provides command-line interface for:
- Running the plugin server
- Scanning for duplicates
- Managing the cache
- Configuration
"""

import click
import logging
import asyncio
import sys
import os
from pathlib import Path
from typing import Optional

# Add the parent directory to the path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from ..models.config import PluginConfig, get_config
from ..services.duplicate_detector import DuplicateDetector
from ..services.cache_service import HashCacheService
from ..services.immich_client import ImmichClient
from ..main import app

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """Immich pHash Plugin - Detect visually similar images."""
    pass


@cli.command()
@click.option(
    "--host",
    default="0.0.0.0",
    help="Host to bind to"
)
@click.option(
    "--port",
    default=3000,
    type=int,
    help="Port to listen on"
)
@click.option(
    "--workers",
    default=4,
    type=int,
    help="Number of worker processes"
)
@click.option(
    "--reload",
    is_flag=True,
    default=False,
    help="Enable auto-reload for development"
)
@click.option(
    "--log-level",
    default="INFO",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]),
    help="Log level"
)
def serve(host: str, port: int, workers: int, reload: bool, log_level: str):
    """Start the pHash plugin server."""
    import uvicorn
    
    logger.info(f"Starting Immich pHash Plugin server on {host}:{port}")
    logger.info(f"Workers: {workers}, Reload: {reload}, Log level: {log_level}")
    
    uvicorn.run(
        "src.main:app",
        host=host,
        port=port,
        reload=reload,
        workers=workers,
        log_level=log_level.lower()
    )


@cli.command()
@click.option(
    "--album-id",
    help="Scan a specific album by ID"
)
@click.option(
    "--album-name",
    help="Scan a specific album by name"
)
@click.option(
    "--threshold",
    default=5,
    type=int,
    help="Similarity threshold (Hamming distance)"
)
@click.option(
    "--hash-type",
    default="phash",
    type=click.Choice(["phash", "ahash", "dhash", "whash"]),
    help="Hash algorithm to use"
)
@click.option(
    "--hash-size",
    default=8,
    type=int,
    help="Hash size in bits"
)
@click.option(
    "--force-recompute",
    is_flag=True,
    default=False,
    help="Force recompute hashes for all images"
)
@click.option(
    "--batch-size",
    default=100,
    type=int,
    help="Number of assets to process in each batch"
)
@click.option(
    "--limit",
    default=None,
    type=int,
    help="Limit the number of assets to scan"
)
def scan(
    album_id: Optional[str],
    album_name: Optional[str],
    threshold: int,
    hash_type: str,
    hash_size: int,
    force_recompute: bool,
    batch_size: int,
    limit: Optional[int]
):
    """Scan for duplicate images."""
    import asyncio
    from ..models.phash import ScanRequest
    
    async def run_scan():
        detector = DuplicateDetector()
        
        request = ScanRequest(
            album_id=album_id,
            album_name=album_name,
            similarity_threshold=threshold,
            hash_type=hash_type,
            hash_size=hash_size,
            force_recompute=force_recompute,
            page_size=batch_size
        )
        
        result = await detector.scan_for_duplicates(request)
        
        if result.success:
            click.echo(click.style("✓ Scan completed successfully", fg="green"))
            click.echo(f"  Processed: {result.total_images} images")
            click.echo(f"  Found: {result.total_duplicates} duplicates")
            click.echo(f"  Time: {result.processing_time:.2f} seconds")
            
            if result.duplicate_groups:
                click.echo(f"\n  Duplicate Groups ({len(result.duplicate_groups)}):")
                for i, group in enumerate(result.duplicate_groups[:10]):  # Show first 10
                    click.echo(f"    Group {i+1}: {group.total_assets} assets")
                    if group.total_assets <= 5:
                        for asset_id in group.asset_ids:
                            click.echo(f"      - {asset_id}")
                    else:
                        click.echo(f"      - {group.representative_asset_id} + {group.total_assets - 1} more")
                
                if len(result.duplicate_groups) > 10:
                    click.echo(f"    ... and {len(result.duplicate_groups) - 10} more groups")
        else:
            click.echo(click.style("✗ Scan failed", fg="red"))
            if result.message:
                click.echo(f"  Error: {result.message}")
            if result.errors:
                for error in result.errors:
                    click.echo(f"  - {error}")
        
        return result
    
    asyncio.run(run_scan())


@cli.command()
@click.option(
    "--asset-id-1",
    required=True,
    help="First asset UUID"
)
@click.option(
    "--asset-id-2",
    required=True,
    help="Second asset UUID"
)
@click.option(
    "--hash-type",
    default="phash",
    type=click.Choice(["phash", "ahash", "dhash", "whash"]),
    help="Hash algorithm to use"
)
def compare(
    asset_id_1: str,
    asset_id_2: str,
    hash_type: str
):
    """Compare two images for similarity."""
    import asyncio
    
    async def run_compare():
        detector = DuplicateDetector()
        result = await detector.compare_images(
            asset_id_1,
            asset_id_2,
            hash_type=hash_type
        )
        
        if result:
            click.echo(f"Asset 1: {result.asset_id_1}")
            click.echo(f"Asset 2: {result.asset_id_2}")
            click.echo(f"Hash type: {result.hash_type}")
            click.echo(f"Hamming distance: {result.hamming_distance}")
            click.echo(f"Similarity score: {result.similarity_score:.2%}")
        else:
            click.echo(click.style("Could not compare images", fg="red"))
    
    asyncio.run(run_compare())


@cli.command()
@click.option(
    "--asset-id",
    required=True,
    help="Asset UUID to find duplicates for"
)
@click.option(
    "--threshold",
    default=5,
    type=int,
    help="Similarity threshold"
)
def duplicates(asset_id: str, threshold: int):
    """Find duplicates for a specific asset."""
    import asyncio
    
    async def find_duplicates():
        detector = DuplicateDetector()
        groups = await detector.get_duplicate_groups_for_asset(asset_id, threshold)
        
        if groups:
            click.echo(f"Found {len(groups)} duplicate groups for asset {asset_id}:")
            for i, group in enumerate(groups):
                click.echo(f"\n  Group {i+1} ({group.total_assets} assets):")
                for other_asset_id in group.asset_ids:
                    if other_asset_id != asset_id:
                        click.echo(f"    - {other_asset_id}")
        else:
            click.echo(f"No duplicates found for asset {asset_id}")
    
    asyncio.run(find_duplicates())


@cli.command()
def cache_size():
    """Show the current cache size."""
    import asyncio
    
    async def show_size():
        cache = HashCacheService()
        size = await cache.get_cache_size()
        click.echo(f"Cache size: {size} entries")
    
    asyncio.run(show_size())


@cli.command()
@click.option(
    "--older-than-days",
    type=int,
    help="Only clear entries older than N days"
)
@click.confirmation_option(
    prompt="Are you sure you want to clear the cache?",
    help="Confirm cache clearing"
)
def cache_clear(older_than_days: Optional[int]):
    """Clear the hash cache."""
    import asyncio
    
    async def clear():
        cache = HashCacheService()
        deleted = await cache.clear_cache(older_than_days=older_than_days)
        
        if older_than_days:
            click.echo(f"Cleared {deleted} entries older than {older_than_days} days")
        else:
            click.echo(f"Cleared {deleted} entries from cache")
    
    asyncio.run(clear())


@cli.command()
@click.option(
    "--asset-id",
    help="Delete hash for a specific asset"
)
@click.confirmation_option(
    prompt="Are you sure you want to clear this hash?",
    help="Confirm hash deletion"
)
def cache_delete(asset_id: str):
    """Delete cached hash for a specific asset."""
    import asyncio
    
    async def delete():
        cache = HashCacheService()
        deleted = await cache.delete_hash(asset_id)
        
        if deleted:
            click.echo(f"Deleted hash for asset {asset_id}")
        else:
            click.echo(f"No hash found for asset {asset_id}")
    
    asyncio.run(delete())


@cli.command()
def config():
    """Show the current configuration."""
    config = get_config()
    
    click.echo("Immich pHash Plugin Configuration")
    click.echo("=" * 40)
    
    click.echo("\nImmich Server:")
    click.echo(f"  URL: {config.immich.server_url}")
    click.echo(f"  Timeout: {config.immich.timeout}s")
    click.echo(f"  Batch size: {config.immich.batch_size}")
    click.echo(f"  Max concurrent: {config.immich.max_concurrent}")
    
    click.echo("\npHash Settings:")
    click.echo(f"  Hash type: {config.hash.hash_type}")
    click.echo(f"  Hash size: {config.hash.hash_size}")
    click.echo(f"  Similarity threshold: {config.hash.similarity_threshold}")
    
    click.echo("\nPlugin Settings:")
    click.echo(f"  Log level: {config.log_level}")
    click.echo(f"  Data directory: {config.data_dir}")
    click.echo(f"  Use cache: {config.use_cache}")
    click.echo(f"  Min image size: {config.min_image_size}px")


@cli.command()
def health():
    """Check the health of the plugin and its dependencies."""
    import asyncio
    from ..models.phash import HealthStatus
    
    async def check_health():
        immich_client = ImmichClient()
        cache_service = HashCacheService()
        config = get_config()
        
        immich_connected = await immich_client.check_connection()
        immich_version = None
        
        if immich_connected:
            immich_version = await immich_client.get_server_version()
        
        cache_size = await cache_service.get_cache_size()
        
        status = "healthy" if immich_connected else "degraded"
        
        click.echo("Plugin Health Status")
        click.echo("=" * 40)
        click.echo(f"Status: {click.style(status.upper(), fg='green' if status == 'healthy' else 'yellow')}")
        click.echo(f"Version: {config.__version__}")
        click.echo(f"Immich connected: {click.style('Yes', fg='green') if immich_connected else click.style('No', fg='red')}")
        
        if immich_version:
            click.echo(f"Immich version: {immich_version}")
        
        click.echo(f"Cache size: {cache_size} entries")
    
    asyncio.run(check_health())


@cli.command()
@click.option(
    "--yes",
    is_flag=True,
    default=False,
    help="Automatically answer yes to prompts"
)
def setup(yes: bool):
    """Interactive setup for the plugin."""
    click.echo("Immich pHash Plugin Setup")
    click.echo("=" * 40)
    
    # Check if .env file exists
    env_path = Path(".env")
    if env_path.exists():
        if not yes:
            click.confirm(
                "A .env file already exists. Overwrite?",
                default=False,
                abort=True
            )
    
    click.echo("\nEnter your Immich server details:")
    
    server_url = click.prompt("Server URL", default="http://localhost:2283")
    api_key = click.prompt("API Key (get from Immich UI: User Settings > API Keys)")
    
    click.echo("\nEnter pHash settings:")
    
    hash_type = click.prompt(
        "Hash algorithm",
        type=click.Choice(["phash", "ahash", "dhash", "whash"]),
        default="phash"
    )
    hash_size = click.prompt("Hash size (bits)", type=int, default=8)
    threshold = click.prompt("Similarity threshold (Hamming distance)", type=int, default=5)
    
    click.echo("\nEnter plugin settings:")
    
    log_level = click.prompt(
        "Log level",
        type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"]),
        default="INFO"
    )
    data_dir = click.prompt("Data directory", default="./data")
    
    # Create .env file
    env_content = f"""# Immich pHash Plugin Configuration
# Generated by setup command

IMMICH_SERVER_URL={server_url}
IMMICH_API_KEY={api_key}

PHASH_HASH_TYPE={hash_type}
PHASH_HASH_SIZE={hash_size}
PHASH_SIMILARITY_THRESHOLD={threshold}

LOG_LEVEL={log_level}
DATA_DIR={data_dir}
"""
    
    env_path.write_text(env_content)
    click.echo(f"\n✓ Configuration saved to {env_path}")
    click.echo("\nYou can now start the plugin with:")
    click.echo(f"  immich-phash serve")


def main():
    """Entry point for the CLI."""
    cli()


if __name__ == "__main__":
    main()
