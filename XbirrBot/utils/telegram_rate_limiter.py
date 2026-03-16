"""
Telegram API Rate Limiter
Only rate limits outgoing Telegram API calls, not command execution.
"""

import asyncio
import time
import logging
from typing import Dict, Any, Callable
from functools import wraps

logger = logging.getLogger(__name__)

class TelegramAPIRateLimiter:
    """Rate limiter specifically for Telegram API calls"""
    
    def __init__(self, max_requests_per_second: float = 10.0):
        self.max_requests_per_second = max_requests_per_second
        self.min_interval = 1.0 / max_requests_per_second  # 0.1 seconds for 10 req/sec
        self.last_request_time = 0.0
        self.request_lock = asyncio.Lock()
        self.stats = {
            'total_requests': 0,
            'delayed_requests': 0,
            'flood_waits': 0
        }
    
    async def wait_if_needed(self):
        """Wait if needed to respect rate limits"""
        async with self.request_lock:
            current_time = time.time()
            time_since_last = current_time - self.last_request_time
            
            if time_since_last < self.min_interval:
                delay = self.min_interval - time_since_last
                logger.debug(f"Rate limiting: waiting {delay:.3f}s")
                await asyncio.sleep(delay)
                self.stats['delayed_requests'] += 1
            
            self.last_request_time = time.time()
            self.stats['total_requests'] += 1
    
    async def handle_flood_wait(self, flood_wait_time: int):
        """Handle FloodWait errors"""
        logger.warning(f"FloodWait: waiting {flood_wait_time} seconds")
        self.stats['flood_waits'] += 1
        await asyncio.sleep(flood_wait_time + 1)  # Add 1 second buffer
    
    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics"""
        return {
            **self.stats,
            'rate_limit': f"{self.max_requests_per_second} req/sec",
            'min_interval': f"{self.min_interval:.3f}s"
        }

# Global rate limiter instance
telegram_rate_limiter = TelegramAPIRateLimiter(max_requests_per_second=10.0)

def rate_limit_telegram_api(func: Callable) -> Callable:
    """
    Decorator to rate limit Telegram API calls.
    Only applies to outgoing API calls, not command execution.
    """
    @wraps(func)
    async def wrapper(*args, **kwargs):
        # Wait for rate limit if needed
        await telegram_rate_limiter.wait_if_needed()
        
        # Try the API call with FloodWait handling
        max_retries = 3
        for attempt in range(max_retries):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                error_str = str(e).lower()
                
                # Handle FloodWait errors
                if 'flood' in error_str or 'too many requests' in error_str:
                    # Extract wait time from error message
                    import re
                    wait_match = re.search(r'(\d+)', str(e))
                    wait_time = int(wait_match.group(1)) if wait_match else 30
                    
                    await telegram_rate_limiter.handle_flood_wait(wait_time)
                    
                    if attempt < max_retries - 1:
                        continue  # Retry
                    else:
                        logger.error(f"Max retries reached for FloodWait: {e}")
                        raise
                else:
                    # Not a FloodWait error, re-raise immediately
                    raise
        
        return None
    
    return wrapper