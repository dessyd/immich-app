"""
Immich pHash Plugin - Detect visually similar images using perceptual hashing.

This plugin integrates with Immich to find duplicate or similar images based on
perceptual hashing (pHash, aHash, dHash) rather than just file checksums.

Features:
- pHash (Perceptual Hash) - detects similar images even with resizing, compression
- aHash (Average Hash) - fast, good for detecting similar images
- dHash (Difference Hash) - simple, works well for cropped images
- Configurable similarity threshold
- Batch processing of existing assets
- Real-time checking on new uploads (via webhooks)
"""

__version__ = "1.0.0"
__author__ = "Python Scraper v2 Plugin"
__license__ = "MIT"
