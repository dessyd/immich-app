"""
Main entry point for the Immich pHash Plugin.

This plugin provides duplicate image detection for Immich using
perceptual hashing (pHash, aHash, dHash, wHash).
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import logging
import uvicorn
from typing import Optional
import sys
import os

from .models.config import PluginConfig, get_config
from .api.routes import router as api_router

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Global config instance
config: Optional[PluginConfig] = None


def get_application_config() -> PluginConfig:
    """Get the application configuration."""
    global config
    if config is None:
        config = get_config()
        config.setup_logging()
    return config


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Immich pHash Plugin",
        description="""
        # Immich pHash Plugin
        
        A plugin for Immich that detects visually similar images using perceptual hashing.
        
        ## Features
        
        - **pHash (Perceptual Hash)**: Detects similar images even with resizing, compression, or format changes
        - **aHash (Average Hash)**: Fast detection of similar images
        - **dHash (Difference Hash)**: Works well for cropped images
        - **wHash (Wavelet Hash)**: Advanced detection for various image modifications
        
        ## How It Works
        
        1. The plugin computes perceptual hashes for your images
        2. It compares hashes using Hamming distance
        3. Images with small Hamming distances are considered similar
        4. Similar images are grouped into duplicate groups
        
        ## Getting Started
        
        1. Configure your Immich server URL and API key
        2. Start the plugin
        3. Run a scan to find duplicates
        4. Use the API endpoints to manage and query duplicates
        
        ## Configuration
        
        Set the following environment variables or use a `.env` file:
        
        ```bash
        # Immich server connection
        IMMICH_SERVER_URL=http://localhost:2283
        IMMICH_API_KEY=your_api_key_here
        
        # pHash algorithm settings
        PHASH_HASH_TYPE=phash  # phash, ahash, dhash, or whash
        PHASH_HASH_SIZE=8      # Hash size in bits (4-16)
        PHASH_SIMILARITY_THRESHOLD=5  # Maximum Hamming distance
        
        # Processing settings
        BATCH_SIZE=100         # Assets per batch
        MAX_CONCURRENT=4       # Concurrent API requests
        
        # Plugin settings
        LOG_LEVEL=INFO
        DATA_DIR=./data
        USE_CACHE=true
        MIN_IMAGE_SIZE=100     # Minimum dimension in pixels
        ```
        
        ## API Endpoints
        
        See the `/api/v1` endpoints for full documentation.
        
        **Main endpoints:**
        - `GET /api/v1/health` - Health check
        - `POST /api/v1/scan` - Scan for duplicates
        - `GET /api/v1/scan/album/{album_id}` - Scan an album
        - `POST /api/v1/compare?asset_id_1=...&asset_id_2=...` - Compare two images
        - `GET /api/v1/asset/{asset_id}/duplicates` - Find duplicates for an asset
        - `POST /api/v1/webhook/new-asset` - Webhook for new uploads
        """,
        version=get_application_config().__version__,
        contact={
            "name": "Python Scraper v2 Plugin",
            "url": "https://github.com/dessyd/python-scraper-v2"
        },
        license_info={
            "name": "MIT"
        }
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Global exception handler
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        logger.error(f"Validation error: {exc.errors()}")
        return JSONResponse(
            status_code=422,
            content={"error": "Validation error", "details": exc.errors()}
        )
    
    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unexpected error: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "message": str(exc)}
        )
    
    # Include API routes
    app.include_router(api_router)
    
    # Root endpoint
    @app.get("/", tags=["Root"])
    @app.get("/api", tags=["Root"])
    @app.get("/api/", tags=["Root"])
    async def root():
        return {
            "name": "Immich pHash Plugin",
            "version": get_application_config().__version__,
            "docs": "/api/v1/docs",
            "redoc": "/api/v1/redoc",
            "health": "/api/v1/health"
        }
    
    # Health check at root level for Kubernetes/liveness probes
    @app.get("/health", tags=["Health"])
    @app.get("/healthz", tags=["Health"])
    async def simple_health():
        return {"status": "ok"}
    
    return app


# Create the application
app = create_app()


# For running with uvicorn directly
if __name__ == "__main__":
    config = get_application_config()
    
    # Run with uvicorn
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=3000,
        reload=False,
        log_level=config.log_level.lower(),
        workers=4
    )


def main():
    """Entry point for running as a module."""
    config = get_application_config()
    
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=3000,
        reload=False,
        log_level=config.log_level.lower(),
        workers=4
    )
