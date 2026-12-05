import time
import logging
import httpx
from typing import Dict, Any, Tuple
from app.core.config import settings
from app.schemas.llm_schemas import ChatCompletionRequest
from app.services.translator import translate_openai_to_gemini, translate_gemini_to_openai

logger = logging.getLogger(__name__)

class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_time_seconds: int = 30):
        self.failure_threshold = failure_threshold
        self.recovery_time = recovery_time_seconds
        
        self.state = "CLOSED" # States: CLOSED, OPEN, HALF_OPEN
        self.failure_count = 0
        self.last_state_change = 0.0

    def allow_request(self) -> bool:
        now = time.time()
        if self.state == "CLOSED":
            return True
            
        if self.state == "OPEN":
            # Check if recovery window has passed
            if now - self.last_state_change > self.recovery_time:
                self.state = "HALF_OPEN"
                self.last_state_change = now
                logger.warning("Primary provider circuit breaker transitioned to HALF_OPEN. Testing connection...")
                return True
            return False
            
        # HALF_OPEN allows a request
        return True

    def record_success(self):
        self.failure_count = 0
        if self.state != "CLOSED":
            logger.info("Primary provider circuit breaker restored to CLOSED state.")
            self.state = "CLOSED"

    def record_failure(self):
        self.failure_count += 1
        now = time.time()
        logger.warning(f"Primary provider failed. Failure count: {self.failure_count}/{self.failure_threshold}")
        
        if self.failure_count >= self.failure_threshold:
            if self.state != "OPEN":
                logger.error(f"Primary provider circuit tripped to OPEN. Tripping for {self.recovery_time} seconds.")
                self.state = "OPEN"
                self.last_state_change = now


class LLMRouter:
    def __init__(self):
        self.primary_breaker = CircuitBreaker()

    async def route_request(self, request: ChatCompletionRequest, request_timeout: float = 6.0) -> Tuple[str, Dict[str, Any]]:
        """
        Routes LLM requests. Attempts Groq (Primary) unless the circuit is open.
        Fails over instantly to Gemini (Fallback) if Groq is offline or times out.
        Returns (provider_name, openai_format_response).
        """
        # Overwrite model if it is a mock or not supported
        groq_model = request.model if not request.model.startswith("gpt-") else settings.PRIMARY_MODEL
        
        # Check if Groq circuit is healthy
        if self.primary_breaker.allow_request():
            logger.info(f"Routing request to Primary provider (Groq) with model '{groq_model}'")
            try:
                async with httpx.AsyncClient() as client:
                    # Construct Groq chat completion request payload (OpenAI-compliant)
                    groq_payload = request.model_dump(exclude_unset=True)
                    groq_payload["model"] = groq_model
                    
                    response = await client.post(
                        f"{settings.GROQ_BASE_URL}/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                            "Content-Type": "application/json"
                        },
                        json=groq_payload,
                        timeout=request_timeout
                    )
                    
                if response.status_code == 200:
                    self.primary_breaker.record_success()
                    return "groq", response.json()
                else:
                    logger.warning(f"Primary provider returned HTTP {response.status_code}: {response.text}")
                    self.primary_breaker.record_failure()
            except Exception as e:
                logger.warning(f"Primary provider exception encountered: {e!r}")
                self.primary_breaker.record_failure()
        else:
            logger.warning("Primary provider circuit is OPEN. Bypassing Groq entirely.")

        # Fallback to Gemini
        return "gemini", await self._fallback_to_gemini(request, settings.FALLBACK_TIMEOUT_SECONDS)

    async def _fallback_to_gemini(self, request: ChatCompletionRequest, timeout: float) -> Dict[str, Any]:
        gemini_model = settings.FALLBACK_MODEL
        logger.info(f"🔄 Routing request to Fallback provider (Gemini) with model '{gemini_model}'")
        
        gemini_payload = translate_openai_to_gemini(request)
        # API key goes in a header (not the URL) so it never shows up in request logs
        gemini_url = f"{settings.GEMINI_BASE_URL}/v1beta/models/{gemini_model}:generateContent"

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    gemini_url,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": settings.GEMINI_API_KEY or "",
                    },
                    json=gemini_payload,
                    timeout=timeout
                )
                
            if response.status_code == 200:
                # Map back to standard OpenAI format
                return translate_gemini_to_openai(response.json(), requested_model=request.model)
            else:
                logger.error(f"Fallback provider (Gemini) returned HTTP {response.status_code}: {response.text}")
                raise httpx.HTTPStatusError(
                    message=f"Gemini API error: {response.text}",
                    request=response.request,
                    response=response
                )
        except Exception as e:
            logger.error(f"Fallback provider (Gemini) execution failed: {e!r}")
            raise httpx.HTTPError(f"Both Primary and Fallback providers failed. Last exception: {e!r}")

# Global router instance to maintain Circuit Breaker states in memory
router_instance = LLMRouter()
