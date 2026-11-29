"""Groq adapter: no secrets or private provider responses in logs/errors."""

from groq import Groq, APIConnectionError, APIStatusError, RateLimitError
from app.core.config import get_settings
from app.core.exceptions import DomainError


class Provider:
    def __init__(self, settings):
        self.settings = settings

    def complete(self, messages, tools=None):
        key = self.settings.groq_api_key
        if not key or not key.get_secret_value():
            raise DomainError("AI_NOT_CONFIGURED", "Groq не настроен на сервере", 503)
        params = dict(
            model=self.settings.groq_model,
            reasoning_effort="high",
            messages=messages,
            max_completion_tokens=5000,
        )
        if tools:
            params.update(tools=tools, tool_choice="auto", parallel_tool_calls=False)
        else:
            params["response_format"] = {"type": "json_object"}
        try:
            with Groq(
                api_key=key.get_secret_value(),
                timeout=self.settings.groq_timeout_seconds,
                max_retries=0,
            ) as client:
                result = client.chat.completions.create(**params)
        except RateLimitError as exc:
            raise DomainError(
                "AI_RATE_LIMIT", "Groq временно ограничил запросы. Повторите позже", 429
            ) from exc
        except (APIConnectionError, APIStatusError) as exc:
            raise DomainError(
                "AI_UNAVAILABLE", "Groq временно недоступен", 503
            ) from exc
        if not result.choices or result.choices[0].finish_reason not in (
            "stop",
            "tool_calls",
        ):
            raise DomainError(
                "AI_INVALID_RESPONSE", "Модель не завершила ответ. Уточните запрос", 502
            )
        return result.choices[0].message.model_dump(
            exclude_none=True, exclude={"reasoning"}
        )


def provider():
    return Provider(get_settings())
