#!/usr/bin/env python3
"""Setup script for the Immich pHash Plugin."""

from setuptools import setup, find_packages

# Read the long description from README
with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="immich-phash-plugin",
    version="1.0.0",
    description="Immich plugin for detecting visually similar images using perceptual hashing (pHash)",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Python Scraper v2 Plugin",
    author_email="plugin@python-scraper-v2.local",
    url="https://github.com/dessyd/python-scraper-v2/tree/main/immich-phash-plugin",
    project_urls={
        "Homepage": "https://github.com/dessyd/python-scraper-v2/tree/main/immich-phash-plugin",
        "Documentation": "https://github.com/dessyd/python-scraper-v2/tree/main/immich-phash-plugin#readme",
        "Repository": "https://github.com/dessyd/python-scraper-v2.git",
        "Issues": "https://github.com/dessyd/python-scraper-v2/issues",
    },
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.11",
    install_requires=[
        "fastapi>=0.104.0",
        "uvicorn[standard]>=0.24.0",
        "httpx>=0.25.0",
        "pydantic>=2.5.0",
        "pydantic-settings>=2.1.0",
        "imagehash>=4.5.0",
        "Pillow>=10.0.0",
        "numpy>=1.24.0",
        "click>=8.1.0",
        "rich>=13.7.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-asyncio>=0.21.0",
            "pytest-cov>=4.1.0",
            "ruff>=0.1.0",
            "mypy>=1.5.0",
            "types-Pillow>=10.0.0",
        ],
        "heic": [
            "pyheif>=0.6.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "immich-phash=immich_phash_plugin.cli.main:main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Multimedia :: Graphics",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Utilities",
    ],
    license="MIT",
    keywords=[
        "immich",
        "plugin",
        "phash",
        "perceptual-hash",
        "duplicate-detection",
        "image-similarity",
    ],
)
