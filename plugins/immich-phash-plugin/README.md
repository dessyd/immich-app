# Immich pHash Plugin

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Immich](https://img.shields.io/badge/immich-plugin-orange.svg)](https://immich.app)

A plugin for [Immich](https://immich.app) that detects **visually similar images** using **perceptual hashing** (pHash). Unlike traditional duplicate detection that only looks at file checksums, this plugin can find images that look the same even if they have been:

- Resized
- Compressed (different quality settings)
- Converted to different formats (JPEG, PNG, WebP, etc.)
- Slightly edited (cropped, color-adjusted, etc.)

## Features

### Supported Hash Algorithms

| Algorithm | Description | Strengths | Weaknesses |
|-----------|-------------|-----------|------------|
| **pHash** | Perceptual Hash | Best for detecting similar images with size/compression changes | Slightly slower |
| **aHash** | Average Hash | Fast, good general-purpose hash | Less sensitive to small changes |
| **dHash** | Difference Hash | Simple, works well for cropped images | Less robust to rotations |
| **wHash** | Wavelet Hash | Advanced, handles various modifications | More complex |

### Core Capabilities

- :mag: **Duplicate Detection**: Find duplicate and similar images across your entire library
- :link: **Album Scanning**: Scan specific albums for duplicates
- :balance_scale: **Similarity Comparison**: Compare any two images to see how similar they are
- :brain: **Smart Caching**: Cache computed hashes for fast repeated scans
- :rocket: **Batch Processing**: Efficiently process large libraries with configurable batch sizes
- :hook: **Webhook Support**: Automatically check new uploads for duplicates
- :gear: **Flexible Configuration**: Adjust hash algorithms, sizes, and similarity thresholds

## Quick Start

### Using Docker (Recommended)

1. **Create a docker-compose.override.yml file**:

```yaml
version: '3.8'

services:
  immich-phash-plugin:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: immich-phash-plugin
    restart: unless-stopped
    ports:
      - "3000:3000"
    volumes:
      - ./immich-phash-plugin/data:/app/data
    environment:
      - IMMICH_SERVER_URL=http://immich-server:2283
      - IMMICH_API_KEY=your_immich_api_key_here
      - PHASH_HASH_TYPE=phash
      - PHASH_SIMILARITY_THRESHOLD=5
    networks:
      - immich_network
    depends_on:
      - immich-server
```

2. **Copy your Immich API key**:
   - Go to Immich web UI → User Settings → API Keys
   - Create a new key and copy it
   - Add it to the `IMMICH_API_KEY` environment variable

3. **Start the plugin**:

```bash
cd /path/to/your/immich-docker-compose
docker-compose up -d immich-phash-plugin
```

4. **Test the plugin**:

```bash
# Health check
curl http://localhost:3000/api/v1/health

# Scan for duplicates
curl -X POST http://localhost:3000/api/v1/scan \
  -H "Content-Type: application/json" \
  -d '{"force_recompute": false}'
```

### Using Python Directly

1. **Clone and install**:

```bash
git clone https://github.com/dessyd/python-scraper-v2.git
cd python-scraper-v2/immich-phash-plugin

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Or install in development mode
pip install -e .
```

2. **Configure the plugin**:

```bash
# Copy the example configuration
cp .env.example .env

# Edit .env with your settings
nano .env  # or use your preferred editor
```

3. **Run the plugin**:

```bash
# Start the server
immich-phash serve

# Or with custom settings
immich-phash serve --host 0.0.0.0 --port 3000 --workers 4
```

4. **Use the CLI**:

```bash
# Scan all assets for duplicates
immich-phash scan

# Scan a specific album
immich-phash scan --album-name "My Vacation"

# Compare two images
immich-phash compare --asset-id-1 aaa-bbb-ccc --asset-id-2 ddd-eee-fff

# Find duplicates for an asset
immich-phash duplicates --asset-id aaa-bbb-ccc
```

## Configuration

### Environment Variables

Create a `.env` file or set environment variables with the following options:

#### Immich Server Settings

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `IMMICH_SERVER_URL` | URL of your Immich server | `http://localhost:2283` | Yes |
| `IMMICH_API_KEY` | API key for authentication | | **Yes** |
| `IMMICH_TIMEOUT` | HTTP timeout in seconds | `30` | No |
| `IMMICH_BATCH_SIZE` | Assets per batch | `100` | No |
| `IMMICH_MAX_CONCURRENT` | Concurrent API requests | `4` | No |

#### pHash Algorithm Settings

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `PHASH_HASH_TYPE` | Hash algorithm (`phash`, `ahash`, `dhash`, `whash`) | `phash` | No |
| `PHASH_HASH_SIZE` | Hash size in bits | `8` | No |
| `PHASH_SIMILARITY_THRESHOLD` | Maximum Hamming distance | `5` | No |

#### Plugin Settings

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `LOG_LEVEL` | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) | `INFO` | No |
| `DATA_DIR` | Directory for cache and data | `./data` | No |
| `USE_CACHE` | Enable caching | `true` | No |
| `MIN_IMAGE_SIZE` | Minimum dimension (pixels) | `100` | No |

### Example Configuration

For a server with strict duplicate detection:

```bash
# Server settings
IMMICH_SERVER_URL=http://192.168.1.100:2283
IMMICH_API_KEY=my_secure_api_key
IMMICH_MAX_CONCURRENT=8

# Strict duplicate detection
PHASH_HASH_TYPE=phash
PHASH_HASH_SIZE=8
PHASH_SIMILARITY_THRESHOLD=2

# Plugin settings
LOG_LEVEL=DEBUG
USE_CACHE=true
```

For fast scanning of large libraries:

```bash
# Server settings
IMMICH_SERVER_URL=http://localhost:2283
IMMICH_API_KEY=my_api_key
IMMICH_MAX_CONCURRENT=10
IMMICH_BATCH_SIZE=200

# Fast but less precise
PHASH_HASH_TYPE=ahash
PHASH_HASH_SIZE=8
PHASH_SIMILARITY_THRESHOLD=8

# Plugin settings
LOG_LEVEL=INFO
USE_CACHE=true
```

## API Documentation

The plugin provides a REST API for integration with other applications. All endpoints are prefixed with `/api/v1/`.

### Base URL

```
http://localhost:3000/api/v1/
```

### Authentication

The plugin uses the Immich API key for authentication with your Immich server. No authentication is required for the plugin API itself (it's assumed to be running in a trusted environment).

### Endpoints

#### Health Check

```
GET /health
```

Check the health status of the plugin and its dependencies.

**Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "immich_connected": true,
  "immich_version": "v1.100.0",
  "cache_size": 5000
}
```

#### Scan for Duplicates

```
POST /scan
```

Scan your Immich library for duplicate images.

**Request:**
```json
{
  "album_id": "optional-album-uuid",
  "album_name": "optional-album-name",
  "added_after": "2024-01-01T00:00:00Z",
  "added_before": "2024-12-31T23:59:59Z",
  "hash_type": "phash",
  "hash_size": 8,
  "similarity_threshold": 5,
  "force_recompute": false,
  "page": 1,
  "page_size": 100
}
```

**Response:**
```json
{
  "success": true,
  "message": "Found 5 duplicate groups",
  "total_images": 1000,
  "total_duplicates": 15,
  "processing_time": 25.5,
  "duplicate_groups": [
    {
      "group_id": "group_0",
      "asset_ids": ["aaa", "bbb", "ccc"],
      "hash_type": "phash",
      "average_similarity": 0.95,
      "representative_asset_id": "aaa",
      "total_assets": 3
    }
  ]
}
```

#### Scan Specific Album

```
GET /scan/album/{album_id}?threshold=5&force_recompute=false
GET /scan/album-by-name/{album_name}?threshold=5&force_recompute=false
```

#### Compare Two Images

```
POST /compare?asset_id_1=aaa&asset_id_2=bbb
```

**Response:**
```json
{
  "asset_id_1": "aaa",
  "asset_id_2": "bbb",
  "similarity_score": 0.85,
  "hamming_distance": 2,
  "hash_type": "phash"
}
```

#### Find Duplicates for an Asset

```
GET /asset/{asset_id}/duplicates?threshold=5
```

**Response:** Array of duplicate groups containing the asset.

#### Get Hash for an Asset

```
GET /asset/{asset_id}/hash?hash_type=phash&hash_size=8
```

**Response:**
```json
{
  "asset_id": "aaa",
  "hash_value": "1a2b3c4d5e6f7890",
  "hash_type": "phash",
  "hash_size": 8,
  "image_width": 1920,
  "image_height": 1080,
  "file_size": 204800,
  "mime_type": "image/jpeg"
}
```

#### Batch Hash Computation

```
POST /assets/hash
```

**Request:**
```json
{
  "asset_ids": ["aaa", "bbb", "ccc"],
  "hash_type": "phash",
  "hash_size": 8,
  "force_recompute": false
}
```

**Response:** Array of hash data objects.

#### Cache Management

```
GET /cache/size              # Get cache size
DELETE /cache                # Clear entire cache
DELETE /cache?older_than_days=30  # Clear old entries
GET /cache/{asset_id}        # Get cached hash
DELETE /cache/{asset_id}     # Delete cached hash
```

#### Webhook for New Uploads

```
POST /webhook/new-asset?asset_id=aaa
```

Configure this as a webhook in Immich to automatically check new uploads for duplicates.

#### Get Configuration

```
GET /config
```

Get the current plugin configuration.

## CLI Reference

The plugin provides a command-line interface for common operations.

### Main Commands

```bash
# Start the server
immich-phash serve [OPTIONS]

# Scan for duplicates
immich-phash scan [OPTIONS]

# Compare two images
immich-phash compare [OPTIONS]

# Find duplicates for an asset
immich-phash duplicates [OPTIONS]

# Cache management
immich-phash cache-size
immich-phash cache-clear [OPTIONS]
immich-phash cache-delete [OPTIONS]

# Configuration
immich-phash config
immich-phash health
immich-phash setup
```

### Options

#### serve command

```bash
immich-phash serve --host 0.0.0.0 --port 3000 --workers 4 --reload --log-level INFO
```

| Option | Description | Default |
|--------|-------------|---------|
| `--host` | Host to bind to | `0.0.0.0` |
| `--port` | Port to listen on | `3000` |
| `--workers` | Number of worker processes | `4` |
| `--reload` | Enable auto-reload | `false` |
| `--log-level` | Log level | `INFO` |

#### scan command

```bash
immich-phash scan --album-id aaa --threshold 5 --hash-type phash --batch-size 100
```

| Option | Description | Default |
|--------|-------------|---------|
| `--album-id` | Scan specific album by ID | |
| `--album-name` | Scan specific album by name | |
| `--threshold` | Similarity threshold | `5` |
| `--hash-type` | Hash algorithm | `phash` |
| `--hash-size` | Hash size in bits | `8` |
| `--force-recompute` | Force recompute hashes | `false` |
| `--batch-size` | Assets per batch | `100` |
| `--limit` | Limit number of assets | |

## Understanding Similarity Thresholds

The similarity threshold is the **maximum Hamming distance** between two hashes to consider them similar.

### How Hamming Distance Works

- Each hash is a binary string (e.g., 64 bits for hash_size=8)
- Hamming distance = number of positions where the bits differ
- Hamming distance of 0 = identical images
- Higher Hamming distance = more different images

### Recommended Thresholds

| Threshold | Description | Use Case |
|-----------|-------------|----------|
| 0-2 | Very strict | Only exact duplicates |
| 3-5 | Strict | Near-identical images |
| 6-8 | Moderate | Similar images |
| 9-12 | Lenient | Broad similarity |
| 13+ | Very lenient | Very broad similarity |

### Example with hash_size=8

- Maximum possible Hamming distance: 64 (all bits differ)
- Threshold of 5: Images with ≤5 differing bits are considered similar
- This typically catches images that are visually very similar

## Performance Considerations

### Time Complexity

| Operation | Complexity | Notes |
|-----------|------------|-------|
| Hash computation | O(n) | Per image, where n is image size |
| Exact duplicate detection | O(n) | Using hash value grouping |
| Near-duplicate detection | O(n²) | Comparing all pairs |

### Optimizations

1. **Caching**: Hashes are cached to avoid recomputation
2. **Batch processing**: Assets are processed in batches
3. **Parallel processing**: Multiple assets are processed concurrently
4. **Early filtering**: Exact matches are grouped first
5. **Size filtering**: Small images are skipped

### Estimated Processing Times

| Library Size | Scan Time (phash, 4 workers) |
|-------------|-----------------------------|
| 1,000 images | ~1-2 minutes |
| 10,000 images | ~10-20 minutes |
| 100,000 images | ~1-2 hours |

*Note: Times are approximate and depend on server performance, image sizes, and network speed.*

## Integration with Immich

### Webhook Configuration

To automatically check new uploads for duplicates:

1. Configure the webhook URL in Immich (if supported)
2. Or use a reverse proxy to forward Immich events to the plugin

Example with nginx:

```nginx
location /immich-webhook/ {
    proxy_pass http://immich-phash-plugin:3000/api/v1/webhook/;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

### Custom Microservices

The plugin can be extended as an Immich microservice. See the [Immich documentation](https://immich.app/docs/developer-guide/microservices) for details.

## Troubleshooting

### Common Issues

#### Connection to Immich Server

**Error:** `Cannot connect to Immich server`

**Solution:**
- Verify `IMMICH_SERVER_URL` is correct
- Check that the Immich server is running
- Ensure the plugin can reach the server (firewall, network)
- Verify the API key is correct

#### Images Not Being Processed

**Error:** `No images processed`

**Solution:**
- Check that you have assets in Immich
- Verify the album ID/name is correct
- Check the date filters
- Ensure images meet the minimum size requirement

#### Cache Issues

**Error:** Cache not working

**Solution:**
- Verify `DATA_DIR` has write permissions
- Check that `USE_CACHE=true`
- Ensure the data directory exists

### Debug Mode

Enable debug logging for more detailed information:

```bash
# Via environment variable
LOG_LEVEL=DEBUG immich-phash serve

# Or in .env file
LOG_LEVEL=DEBUG
```

### View Logs

```bash
# Docker
 docker logs immich-phash-plugin

# Direct
cat /path/to/logs
```

## Contributing

Contributions are welcome! Please feel free to submit issues, suggestions, or pull requests.

### Development Setup

```bash
# Clone the repository
git clone https://github.com/dessyd/python-scraper-v2.git
cd python-scraper-v2/immich-phash-plugin

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install in development mode
pip install -e .[dev]

# Run tests
pytest

# Run linting
ruff check .
ruff format --check .

# Run type checking
mypy .
```

### Project Structure

```
immich-phash-plugin/
├── src/
│   ├── __init__.py          # Package initialization
│   ├── main.py               # FastAPI application entry point
│   ├── models/
│   │   ├── __init__.py       # Model exports
│   │   ├── config.py         # Configuration models
│   │   └── phash.py          # pHash result models
│   ├── services/
│   │   ├── __init__.py       # Service exports
│   │   ├── immich_client.py  # Immich API client
│   │   ├── phash_service.py  # pHash computation service
│   │   ├── cache_service.py  # Hash caching service
│   │   └── duplicate_detector.py  # Duplicate detection service
│   └── api/
│       ├── __init__.py       # API exports
│       └── routes.py         # API endpoint routes
│   └── cli/
│       ├── __init__.py       # CLI exports
│       └── main.py           # CLI commands
├── Dockerfile                # Docker build file
├── docker-compose.yml       # Docker Compose configuration
├── requirements.txt          # Python dependencies
├── pyproject.toml           # Project metadata
├── setup.py                 # Setup script
├── README.md                # This documentation
├── .env.example             # Example configuration
└── .gitignore               # Git ignore rules
```

### Adding New Features

1. Create a new service or extend an existing one
2. Add API endpoints in `src/api/routes.py`
3. Add CLI commands in `src/cli/main.py`
4. Update the documentation

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [Immich](https://immich.app) - The open-source self-hosted photo and video management solution
- [imagehash](https://github.com/JohannesBuchner/imagehash) - The Python library for perceptual hashing
- [FastAPI](https://fastapi.tiangolo.com) - The modern Python web framework
- [pHash](https://en.wikipedia.org/wiki/Perceptual_hashing) - The perceptual hashing algorithm

## Related Projects

- [immich-deduper](https://github.com/RazgrizHsu/immich-deduper) - Another duplicate detection tool for Immich
- [immich_duplicate_finder](https://github.com/vale46n1/immich_duplicate_finder) - Comprehensive duplicate finder
- [immich-photo-manager](https://github.com/drolosoft/immich-photo-manager) - MCP server with duplicate detection

---

**Happy duplicate hunting!** :detective:
