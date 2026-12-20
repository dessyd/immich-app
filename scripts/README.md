# Immich Duplicates Cleanup Scripts

This directory contains scripts for detecting and removing duplicate images in Immich using the pHash plugin.

## Available Scripts

### 1. `clean_duplicates.sh` (Recommended)
Automated duplicate detection and removal script.

**Usage:**
```bash
# Basic usage (auto mode)
./clean_duplicates.sh

# Dry run (show what would be deleted)
./clean_duplicates.sh --dry-run

# Custom similarity threshold
./clean_duplicates.sh --threshold 8

# Don't empty trash (keep in trash)
./clean_duplicates.sh --no-trash-empty

# Custom log file
./clean_duplicates.sh --log /path/to/my_log.log

# All options combined
./clean_duplicates.sh --dry-run --threshold 8 --log cleanup.log
```

**Options:**
- `--dry-run`: Show what would be deleted without actually deleting
- `--no-trash-empty`: Don't empty the trash after moving duplicates there
- `--threshold N`: Set similarity threshold (0-64, default: 5)
- `--log FILE`: Custom log file location

**Process:**
1. Scans for duplicates using pHash plugin
2. Moves duplicates to trash (Immich v4 API)
3. Optionally empties trash for permanent deletion
4. Logs all actions

### 2. `clean_duplicates_auto.sh`
Legacy script - automatically moves duplicates to trash and asks to empty.

**Usage:**
```bash
./clean_duplicates_auto.sh
```

### 3. `delete_duplicates_from_scan.sh`
Interactive script - asks for confirmation before each deletion.

**Usage:**
```bash
./delete_duplicates_from_scan.sh
```

## How It Works

### Immich v4 API Behavior
In Immich v4, the DELETE endpoint works differently:
- `DELETE /api/assets` with body `{"ids": [...]}` → **Moves to trash** (sets isTrashed: true)
- `POST /api/trash/empty` → **Permanently deletes** all trashed assets

### pHash Plugin
The plugin uses perceptual hashing to detect visually similar images:
- **pHash**: Perceptual Hash - resistant to resizing
- **aHash**: Average Hash - fast, good for minor changes
- **dHash**: Difference Hash - good for cropped images
- **wHash**: Wavelet Hash - very accurate but slow

## Configuration

Edit `.env.config` to adjust pHash settings:

```bash
# Hash algorithm
PHASH_HASH_TYPE=phash

# Hash size (bits)
PHASH_HASH_SIZE=8

# Similarity threshold (0-64)
PHASH_SIMILARITY_THRESHOLD=5

# Minimum image size (pixels)
PHASH_MIN_IMAGE_SIZE=100

# Processing batch size
PHASH_BATCH_SIZE=100
PHASH_MAX_CONCURRENT=4
```

## Examples

### Quick cleanup
```bash
cd /home/dd/immich-app
./scripts/clean_duplicates.sh
```

### Dry run first
```bash
cd /home/dd/immich-app
./scripts/clean_duplicates.sh --dry-run
```

### Scheduled cleanup (cron)
```bash
# Add to crontab (runs every Sunday at 2 AM)
0 2 * * 0 cd /home/dd/immich-app && ./scripts/clean_duplicates.sh --log logs/cleanup_$(date +\%Y\%m\%d).log
```

### With custom threshold
```bash
# More strict (lower threshold = fewer but more accurate duplicates)
./scripts/clean_duplicates.sh --threshold 3

# More lenient (higher threshold = more but possibly false positives)
./scripts/clean_duplicates.sh --threshold 10
```

## Logs

All operations are logged to `logs/clean_duplicates_YYYYMMDD_HHMMSS.log` by default.

## Troubleshooting

### "Cannot DELETE /api/assets"
Ensure you're using Immich v4 API. The DELETE endpoint expects:
- Method: DELETE
- URL: /api/assets
- Body: {"ids": ["uuid1", "uuid2", ...]}
- Headers: x-api-key: YOUR_KEY

### "Cannot POST /api/trash/empty"
This endpoint exists in Immich v4 to permanently delete all trashed assets.

### Script returns 0 duplicates but you know there are some
Try:
```bash
# Force recompute hashes (ignore cache)
./scripts/clean_duplicates.sh --dry-run

# Or clear the cache first
curl -X DELETE http://localhost:3001/api/v1/cache
```

## Manual Operations

### Check for duplicates
```bash
curl -X POST http://localhost:3001/api/v1/scan \
  -H "Content-Type: application/json" \
  -d '{"similarity_threshold": 5, "force_recompute": true}' | jq
```

### Move specific asset to trash
```bash
curl -X DELETE http://localhost:2283/api/assets \
  -H "x-api-key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ids": ["ASSET_UUID"]}'
```

### Empty trash (permanent deletion)
```bash
curl -X POST http://localhost:2283/api/trash/empty \
  -H "x-api-key: YOUR_KEY"
```

### Check trash contents
```bash
# List all trashed assets
curl -s "http://localhost:2283/api/assets?is-trashed=true&page=1&size=100" \
  -H "x-api-key: YOUR_KEY" | jq
```
