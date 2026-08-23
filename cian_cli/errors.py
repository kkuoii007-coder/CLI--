"""Кастомные исключения."""

from __future__ import annotations


class CianSearchError(Exception):
    """Ошибка поиска через Циан."""


class CianTimeoutError(CianSearchError):
    """Превышен таймаут поиска."""


class CianCaptchaError(CianSearchError):
    """Циан показал CAPTCHA."""


class LLMError(Exception):
    """Ошибка LLM."""
