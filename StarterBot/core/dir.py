"""
Directory Setup Module for StarterBot.

Ensures required working directories exist at startup.
"""

import os

from ..logging import LOGGER

logger = LOGGER(__name__)

# Directories the bot expects at runtime.
REQUIRED_DIRS = ["downloads", "cache"]


def dirr():
    """Create required directories if they don't already exist."""
    for name in REQUIRED_DIRS:
        os.makedirs(name, exist_ok=True)

    logger.info("Required directories verified.")
