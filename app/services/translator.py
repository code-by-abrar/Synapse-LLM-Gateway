from typing import Dict, Any, List, Optional
import time
import uuid
from app.schemas.llm_schemas import ChatCompletionRequest

def translate_openai_to_gemini(request: ChatCompletionRequest) -> Dict[str, Any]:
    """
    Adapts an OpenAI-style ChatCompletionRequest to Google Gemini's REST API payload.
    """
    contents: List[Dict[str, Any]] = []
    system_instruction: Optional[Dict[str, Any]] = None

    for message in request.messages:
        if message.role == "system":
            system_instruction = {
                "parts": [{"text": message.content}]
            }
        else:
            # Map role names: user -> user, assistant -> model
            gemini_role = "user" if message.role == "user" else "model"
            contents.append({
                "role": gemini_role,
                "parts": [{"text": message.content}]
            })

    # Prepare generation configuration details
    generation_config: Dict[str, Any] = {}
    if request.temperature is not None:
        generation_config["temperature"] = request.temperature
    if request.max_tokens is not None:
        generation_config["maxOutputTokens"] = request.max_tokens
    if request.top_p is not None:
        generation_config["topP"] = request.top_p

    payload: Dict[str, Any] = {
        "contents": contents
    }

    if system_instruction:
        payload["systemInstruction"] = system_instruction
    if generation_config:
        payload["generationConfig"] = generation_config

    return payload

def translate_gemini_to_openai(gemini_response: Dict[str, Any], requested_model: str) -> Dict[str, Any]:
    """
    Translates Gemini API's JSON response back into standard OpenAI ChatCompletionResponse structure.
    """
    try:
        candidate = gemini_response["candidates"][0]
        content = candidate["content"]
        text_response = content["parts"][0]["text"]
        finish_reason = candidate.get("finishReason", "STOP").lower()
        if finish_reason == "stop":
            finish_reason = "stop"
        elif finish_reason == "max_tokens":
            finish_reason = "length"
    except (KeyError, IndexError):
        text_response = "Error parsing response from Gemini provider."
        finish_reason = "error"

    usage_meta = gemini_response.get("usageMetadata", {})
    prompt_tokens = usage_meta.get("promptTokenCount", 0)
    completion_tokens = usage_meta.get("candidatesTokenCount", 0)
    total_tokens = usage_meta.get("totalTokenCount", 0)

    # Fallback estimate in case token count is missing
    if total_tokens == 0:
        completion_tokens = max(1, int(len(text_response.split()) * 1.3))
        prompt_tokens = 5
        total_tokens = prompt_tokens + completion_tokens

    choice = {
        "index": 0,
        "message": {
            "role": "assistant",
            "content": text_response
        },
        "finish_reason": finish_reason
    }

    return {
        "id": f"chatcmpl-{uuid.uuid4()}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": requested_model,
        "choices": [choice],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens
        }
    }
