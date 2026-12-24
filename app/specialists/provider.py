"""Provider bridge for specialist agents: reuses the Academic V2 provider chain.

Mevcut study_provider hedef zinciri + provider_budget bütçeleri kullanılır;
ikinci bir provider altyapısı kurulmaz. Tüm çağrılar rezervasyonla yapılır ve
dilim üst sınırları learning_loop tarafından zapt edilir.
"""
from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)


class SpecialistUnavailable(RuntimeError):
    """Sağlayıcı zinciri yanıt veremedi; kullanıcıya güvenli mesaj gösterilir."""


def agents_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_AGENTS_ENABLED") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(low, min(high, value))


def max_questions_per_run() -> int:
    return _int_env("SPECIALIST_MAX_QUESTIONS_PER_RUN", 8, 1, 50)


def max_provider_calls_per_run() -> int:
    return _int_env("SPECIALIST_MAX_PROVIDER_CALLS_PER_RUN", 24, 3, 200)


def auto_chain_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_LEARNING_AUTO_CHAIN") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def generate_text(*, system_prompt: str, prompt: str, temperature: float = 0.2,
                  max_output_tokens: int = 2400, purpose: str = "specialist") -> tuple[str, str]:
    """Sağlayıcı zincirinden ilk başarılı yanıtı döndürür. Returns (text, provider:model)."""
    from app.provider_budget import reservation
    from app.study_provider import get_generation_targets, get_provider, StudyProviderError

    errors: list[str] = []
    for target in get_generation_targets("complex"):
        try:
            provider = get_provider(target.provider)
            with reservation(target.provider, target.model):
                raw = provider.generate(
                    model=target.model, system_prompt=system_prompt, history=[],
                    prompt=prompt, temperature=temperature,
                    max_output_tokens=max_output_tokens)
            text = (raw or "").strip()
            if text:
                return text, f"{target.provider}:{target.model}"
            errors.append(f"{target.provider}: empty")
        except Exception as exc:  # ProviderBusy, StudyProviderError, network
            errors.append(f"{target.provider}: {type(exc).__name__}")
            logger.info("specialist provider target failed purpose=%s target=%s error=%s",
                        purpose, target.provider, type(exc).__name__)
    raise SpecialistUnavailable("; ".join(errors[-3:]) or "no provider targets")


def extract_json_object(text: str) -> dict:
    """Sağlayıcı metninden ilk geçerli JSON nesnesini çıkarır (kod bloğu toleranslı)."""
    if not text:
        raise SpecialistUnavailable("empty model output")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(cleaned[start:end + 1])
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    raise SpecialistUnavailable("model did not return JSON")
