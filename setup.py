"""Setup configuration for bobbler."""

from setuptools import setup, find_packages
from pathlib import Path

# Read the README file
readme_file = Path(__file__).parent / "README.md"
long_description = readme_file.read_text(encoding="utf-8") if readme_file.exists() else ""

setup(
    name="bobbler",
    version="1.0.1",
    author="skeeeee",
    author_email="skeeeee@users.noreply.github.com",
    description="iPod .scrobbler.log to Last.fm submission tool (refactored)",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/skeeeee/bobbler",
    packages=find_packages(),
    python_requires=">=3.9",
    entry_points={
        "console_scripts": [
            "bobbler=bobbler.cli:cli",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Multimedia :: Sound/Audio",
    ],
    keywords="ipod scrobbler lastfm music",
    license="MIT",
)
