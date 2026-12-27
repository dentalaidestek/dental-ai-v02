"""Kullanıcı olayıyla uyanan sağlayıcı ısıtması; boşta zamanlayıcı yok.

Canlı ölçüm (V53 öğrenci oturumu, gerçek 11 bölümlük radyoloji dersinde):
servis açılışından sonraki İLK sağlayıcı çağrısı ~40-52 sn rostlanıyor
(soğuk yol), izleyen aynı çağrılar 11-15 sn. Kullanıcı soruyu yazmadan önce
ders ekranını açar ve uygulama timeline/index-status yoklar; bu olaylar arka
planda sağlayıcı yolunu ısıtır, ilk gerçek soru soğuk cezayı ödemediği için
~70 sn yerine ~30-35 sn'de yanıtlanır.

İlkeler: olay-tetikli (boşta zamanlayıcı yok, kimse kullanmıyorsa çağrı
yok), en fazla 20 dakikada bir, tek deneme, başarısızlık sessizce yutulur —
ısıtma hiçbir kullanıcı isteğini etkilemez.
"""
from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger('uvicorn.error.academic_provider_warmup')

_LOCK = threading.Lock()
_LAST_WARMED = 0.0
WARMUP_INTERVAL_SECONDS = 20 * 60


def _claim_warmup_slot(now: float) -> bool:
    """Aynı anda tek ısıtma; aralık içinde tekrar tetiklenmez."""
    global _LAST_WARMED
    with _LOCK:
        if now - _LAST_WARMED < WARMUP_INTERVAL_SECONDS:
            return False
        _LAST_WARMED = now
        return True


def warm_from_user_event() -> None:
    """Bir kullanıcı GET'i (timeline/index-status/aktif çalışma) tarafından
    arka planda çağrılır. Gerçek bir istek gibi aynı sağlayıcı yolunu
    (SYSTEM + SCHEMA + planner modeli) minik bir istemle ısıtır."""
    if not _claim_warmup_slot(time.time()):
        return
    try:
        from app.academic_provider_config import academic_target
        from app.study_provider import GeminiStudyProvider
        from app.academic_request_understanding import SYSTEM, SCHEMA
        target = academic_target('planner')
        if target.provider != 'gemini':
            # Yalnız Gemini yolu ölçüldü; diğer sağlayıcılar için varsayım yok.
            return
        provider = GeminiStudyProvider()
        if not provider.api_key:
            return
        provider.timeout = 75          # soğuk yol açılış cezasını karşılasın
        provider.max_attempts = 1      # ısıtma için ücretli yeniden deneme yok
        provider.response_schema = SCHEMA
        started = time.time()
        provider.generate(model=target.model, system_prompt=SYSTEM, history=[],
                          prompt='selam', temperature=0, max_output_tokens=256)
        logger.info('Academic provider warm-up provider=gemini model=%s elapsed=%.1fs',
                    target.model, time.time() - started)
    except Exception:
        # Isıtma en iyi çabadır; sağlayıcı düşükse sessizce atlanır ve bir
        # sonraki kullanıcı olayında aralık dolunca yeniden denenir.
        logger.info('Academic provider warm-up skipped')


def _reset_for_tests(last_warmed: float = 0.0) -> None:
    global _LAST_WARMED
    with _LOCK:
        _LAST_WARMED = last_warmed
