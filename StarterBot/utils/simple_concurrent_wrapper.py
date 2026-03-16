"""
Simple Concurrent Wrapper
Makes ALL bot commands run concurrently without any rate limiting on commands.
"""

import asyncio
import time
import logging
from typing import Dict, Any, Callable
from functools import wraps

logger = logging.getLogger(__name__)


class SimpleConcurrentManager:
    """Simple manager that makes all commands run concurrently."""

    def __init__(self):
        self.active_tasks: Dict[str, asyncio.Task] = {}
        self.command_stats = {}
        self.total_commands = 0
        self.max_concurrent = 0

    async def execute_concurrent(self, original_handler: Callable, *args, **kwargs):
        task_id = f"{original_handler.__name__}_{id(args)}_{time.time()}"
        try:
            await asyncio.sleep(0.2)
            self.total_commands += 1
            command_name = original_handler.__name__
            self.command_stats[command_name] = self.command_stats.get(command_name, 0) + 1
            current_concurrent = len(self.active_tasks) + 1
            if current_concurrent > self.max_concurrent:
                self.max_concurrent = current_concurrent
            task = asyncio.create_task(original_handler(*args, **kwargs))
            self.active_tasks[task_id] = task
            result = await task
            return result
        except Exception as e:
            logger.error(f"Error in concurrent execution of {original_handler.__name__}: {e}")
            return None
        finally:
            if task_id in self.active_tasks:
                del self.active_tasks[task_id]

    def wrap_handler(self, original_handler: Callable) -> Callable:
        @wraps(original_handler)
        async def wrapped_handler(*args, **kwargs):
            return await self.execute_concurrent(original_handler, *args, **kwargs)
        return wrapped_handler

    def get_stats(self) -> Dict[str, Any]:
        return {
            "active_tasks": len(self.active_tasks),
            "total_commands": self.total_commands,
            "max_concurrent": self.max_concurrent,
            "command_stats": dict(self.command_stats),
        }


simple_concurrent_manager = SimpleConcurrentManager()
