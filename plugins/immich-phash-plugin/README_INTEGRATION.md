# Immich pHash Plugin - Integration Guide

This directory contains the pHash (perceptual hash) plugin for Immich, which detects visually similar/duplicate images.

## Overview

The plugin uses perceptual hashing algorithms (pHash, aHash, dHash, wHash) to identify images that are visually similar, even if they have been:
- Resized
- Compressed
- Re-encoded
- Slightly modified

## Installation

The plugin is automatically built and integrated with the main Immich stack via Docker Compose.

### Prerequisites

- Docker and Docker Compose
- Immich v4.x
- Python 3.11+ (for development)

## Configuration

Add the following variables to your `.env.config` file:

```bash
# pHash Plugin Configuration
PHASH_LOG_LEVEL=INFO              # DEBUG, INFO, WARNING, ERROR
PHASH_HASH_TYPE=phash             # phash, ahash, dhash, whash
PHASH_HASH_SIZE=8                 # Hash size in bits (8-16)
PHASH_SIMILARITY_THRESHOLD=5      # Maximum Hamming distance (0-64)
PHASH_DATA_DIR=/app/data
PHASH_USE_CACHE=true
PHASH_MIN_IMAGE_SIZE=100          # Minimum dimension in pixels
PHASH_BATCH_SIZE=100              # Assets per batch
PHASH_MAX_CONCURRENT=4             # Concurrent API requests
IMMICH_TIMEOUT=30                 # Immich API timeout (seconds)
```

Add your Immich API key to `.env.secrets`:

```bash
IMMICH_API_KEY=your_api_key_here
```

## Usage

### Starting the Plugin

The plugin starts automatically with:

```bash
docker compose up -d
```

### API Endpoints

The plugin exposes the following endpoints on port 3001:

- `GET /health` - Health check
- `GET /api/v1/health` - Detailed health check
- `GET /` - Plugin info
- `GET /api/v1/scan` - Start a duplicate scan
- `GET /api/v1/asset/{asset_id}/duplicates` - Find duplicates for a specific asset
- `POST /api/v1/compare` - Compare two images

### CLI Commands (for development)

```bash
# Start the server
python -m src.cli.main serve

# Scan for duplicates
python -m src.cli.main scan --threshold 5

# Compare two images
python -m src.cli.main compare --asset-id-1 UUID1 --asset-id-2 UUID2

# Find duplicates for an asset
python -m src.cli.main duplicates --asset-id UUID

# Check cache size
python -m src.cli.main cache-size

# Show configuration
python -m src.cli.main config

# Health check
python -m src.cli.main health
```

## Docker Configuration

The plugin is configured in `compose.yml`:

```yaml
immich-phash-plugin:
  build:
    context: ./plugins/immich-phash-plugin
    dockerfile: Dockerfile
  ports:
    - "3001:3000"
  environment:
    - IMMICH_SERVER_URL=http://immich-server:2283
    - PHASH_LOG_LEVEL=${PHASH_LOG_LEVEL:-INFO}
    # ... other PHASH_* variables
  volumes:
    - phash-cache:/app/data
  env_file:
    - .env.config
    - .env.secrets
  depends_on:
    - immich-server
```

## Supported Hash Algorithms

| Algorithm | Description | Speed | Accuracy |
|-----------|-------------|-------|----------|
| pHash | Perceptual Hash | Medium | High |
| aHash | Average Hash | Fast | Medium |
| dHash | Difference Hash | Fast | Medium |
| wHash | Wavelet Hash | Slow | Very High |

## Performance Considerations

- **Batch Size**: Larger batches reduce API overhead but increase memory usage
- **Hash Size**: Smaller hashes (8 bits) are faster but less accurate
- **Threshold**: Lower thresholds detect fewer but more accurate duplicates
- **Concurrency**: More concurrent requests speed up scanning but may overload the server

## Troubleshooting

### Plugin not starting

Check the logs:
```bash
docker compose logs immich-phash-plugin
```

Ensure:
1. `IMMICH_API_KEY` is set in `.env.secrets`
2. Immich server is running and accessible at `http://immich-server:2283`
3. Port 3001 is not already in use

### Connection errors

Verify that:
1. The Immich server URL is correct
2. The API key is valid
3. The plugin can reach the Immich server (check Docker network)

### Performance issues

Reduce `PHASH_MAX_CONCURRENT` and `PHASH_BATCH_SIZE` if the Immich server is under heavy load.

## License

MIT License - See LICENSE file in the plugin directory.
