"""API client for external AI service with error handling and retry logic."""
import httpx
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum
import time
from config import AI_API_BASE_URL, AI_API_TOKEN
from strings.instruction import Instruction

logger = logging.getLogger(__name__)


class AI_APIErrorType(Enum):
    NETWORK_ERROR = "network_error"
    TIMEOUT_ERROR = "timeout_error"
    AUTH_ERROR = "auth_error"
    RATE_LIMIT_ERROR = "rate_limit_error"
    SERVER_ERROR = "server_error"
    INVALID_RESPONSE = "invalid_response"
    UNKNOWN_ERROR = "unknown_error"


@dataclass
class AI_APIConfig:
    base_url: str = AI_API_BASE_URL
    token: str = AI_API_TOKEN
    model: str = "@cf/meta/llama-4-scout-17b-16e-instruct"
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    fallback_message: str = "Sorry, I couldn't process your request right now."


@dataclass
class AI_APIResponse:
    success: bool
    content: str
    error_type: Optional[AI_APIErrorType] = None
    status_code: Optional[int] = None
    response_time: Optional[float] = None


class AIAPIClient:
    def __init__(self, config: Optional[AI_APIConfig] = None):
        self.config = config or AI_APIConfig()
        self.session = self._create_session()

    def _create_session(self) -> httpx.Client:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "StarterBot-Bot/1.0",
        }
        if self.config.token:
            headers["Authorization"] = f"Bearer {self.config.token}"
        return httpx.Client(headers=headers, timeout=self.config.timeout)

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "AIAPIClient":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.session.close()
        except Exception:
            pass

    def get_response(self, user_message: str) -> str:
        api_response = self._make_request_with_retry(user_message)
        if api_response.success:
            return api_response.content
        return self.config.fallback_message

    def _make_request_with_retry(self, user_message: str) -> AI_APIResponse:
        last_response: Optional[AI_APIResponse] = None
        for attempt in range(self.config.max_retries):
            try:
                response = self._make_single_request(user_message)
                if response.success or response.error_type not in [
                    AI_APIErrorType.NETWORK_ERROR,
                    AI_APIErrorType.TIMEOUT_ERROR,
                    AI_APIErrorType.SERVER_ERROR,
                ]:
                    return response
                last_response = response
                if attempt < self.config.max_retries - 1:
                    delay = self.config.retry_delay * (2 ** attempt)
                    time.sleep(delay)
            except Exception as e:
                logger.error("Unexpected error during AI API request: %s", e)
                last_response = AI_APIResponse(
                    success=False, content="",
                    error_type=AI_APIErrorType.UNKNOWN_ERROR,
                )
        return last_response or AI_APIResponse(
            success=False, content="",
            error_type=AI_APIErrorType.UNKNOWN_ERROR,
        )

    def _make_single_request(self, user_message: str) -> AI_APIResponse:
        start_time = time.time()
        payload = {
            "messages": [
                {"role": "system", "content": Instruction.system_prompt()},
                {"role": "user", "content": user_message},
            ]
        }
        url = f"{self.config.base_url}{self.config.model}"
        try:
            response = self.session.post(url, json=payload)
            response_time = time.time() - start_time
            return self._process_response(response, response_time)
        except httpx.TimeoutException:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.TIMEOUT_ERROR,
                response_time=time.time() - start_time,
            )
        except httpx.ConnectError:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.NETWORK_ERROR,
                response_time=time.time() - start_time,
            )
        except httpx.RequestError:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.NETWORK_ERROR,
                response_time=time.time() - start_time,
            )

    def _process_response(self, response: httpx.Response, response_time: float) -> AI_APIResponse:
        try:
            data = response.json()
        except ValueError:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.INVALID_RESPONSE,
                status_code=getattr(response, "status_code", None),
                response_time=response_time,
            )
        if response.status_code == 401:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.AUTH_ERROR,
                status_code=response.status_code, response_time=response_time,
            )
        elif response.status_code == 429:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.RATE_LIMIT_ERROR,
                status_code=response.status_code, response_time=response_time,
            )
        elif response.status_code >= 500:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.SERVER_ERROR,
                status_code=response.status_code, response_time=response_time,
            )
        elif not response.is_success:
            return AI_APIResponse(
                success=False, content="",
                error_type=AI_APIErrorType.UNKNOWN_ERROR,
                status_code=response.status_code, response_time=response_time,
            )
        if data.get("success", False):
            content = data.get("result", {}).get("response", "")
            if content:
                return AI_APIResponse(
                    success=True, content=content,
                    status_code=response.status_code, response_time=response_time,
                )
        return AI_APIResponse(
            success=False, content="",
            error_type=AI_APIErrorType.INVALID_RESPONSE,
            status_code=response.status_code, response_time=response_time,
        )


_ai_client_instance: Optional[AIAPIClient] = None


def get_ai_api_client() -> AIAPIClient:
    global _ai_client_instance
    if _ai_client_instance is None:
        _ai_client_instance = AIAPIClient()
    return _ai_client_instance
