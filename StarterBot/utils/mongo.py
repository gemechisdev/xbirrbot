from motor.motor_asyncio import AsyncIOMotorClient as MongoCli

from config import MONGO_DB_URI, BOT_NAME

mongo = MongoCli(MONGO_DB_URI)
db = mongo[BOT_NAME or "StarterBot"]
