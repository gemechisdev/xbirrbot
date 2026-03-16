"""
MongoDB Connection Module for StarterBot.

Provides both async (Motor) and sync (PyMongo) database handles.
The database name defaults to the configured BOT_NAME.
"""

from motor.motor_asyncio import AsyncIOMotorClient as _mongo_client_
from pymongo import MongoClient

import config

from ..logging import LOGGER

logger = LOGGER(__name__)

# Connection settings optimised for typical cloud deployments.
MONGO_SETTINGS = {
    "serverSelectionTimeoutMS": 5000,
    "connectTimeoutMS": 10000,
    "socketTimeoutMS": 20000,
    "heartbeatFrequencyMS": 10000,
    "retryWrites": True,
    "w": "majority",
    "maxPoolSize": 10,
    "minPoolSize": 1,
    "maxIdleTimeMS": 30000,
    "waitQueueTimeoutMS": 5000,
}

if not config.MONGO_DB_URI:
    logger.warning(
        "MONGO_DB_URI is not set. MongoDB features will be unavailable."
    )
    motor_db = None
    pymongodb = None
    mongodb = None
else:
    try:
        _mongo_async_ = _mongo_client_(config.MONGO_DB_URI, **MONGO_SETTINGS)
        _mongo_sync_ = MongoClient(config.MONGO_DB_URI, **MONGO_SETTINGS)

        # Use BOT_NAME as the database name for easy identification.
        _db_name = config.BOT_NAME or "StarterBot"
        motor_db = _mongo_async_[_db_name]
        pymongodb = _mongo_sync_[_db_name]

        # Backward-compatible alias used throughout the codebase.
        mongodb = motor_db

        logger.info("MongoDB connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        raise
