"""
Core package for XbirrBot.

Re-exports the main components used during bot initialisation.
"""

from .bot import Hotty
from .dir import dirr
from .git import git
from .mongo import pymongodb, motor_db, mongodb
