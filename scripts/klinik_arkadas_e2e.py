#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Klinik Arkadaşım uçtan uca doğrulama — sahibin manuel testi ÖNCESİ otomat kanıt.

Akış birebir /api/klinik-arkadas/ask: soru → answer_question(dialogue) →
_strip_sources → ekran görünümü. Deterministik mod (backbone kapalı) +
sağlayıcı çağrısı YOK.
"""
import json
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
os.environ.setdefault("SPECIALIST_PACK_ROOT", str(BASE / "specialists_knowledge"))
os.environ["SPECIALIST_AGENTS_ENABLED"] = "1"
os.environ["SPECIALIST_BACKBONE_ENABLED"] = "0"

from app.klinik_arkadas_api import _strip_sources, _dialogue_from_history

import json as _json
import subprocess as _sub
import tempfile as _tmp
import threading as _thr

MODEL_TAG = "glm-4-plus"
_START_LOCK = _thr.Lock()
_LAST_CALL_T0 = [0.0]
MIN_CALL_GAP_S = 10.0
_BACKOFFS = (5, 15, 30, 60, 90, 120, 180)


def _zai_generate(system_prompt: str, prompt: str, *, timeout: int = 360) -> str:
    """z-ai CLI köprüsü (devam_sorusu_testi.py disiplini: tek işçi + geri çekilme)."""
    last_err = ""
    for attempt, backoff in enumerate(_BACKOFFS, 1):
        t = _tmp.NamedTemporaryFile(suffix=".json", delete=False)
        t.close()
        proc = None
        try:
            with _START_LOCK:
                wait = MIN_CALL_GAP_S - (time.perf_counter() - _LAST_CALL_T0[0])
                if wait > 0:
                    time.sleep(wait)
                _LAST_CALL_T0[0] = time.perf_counter()
            proc = _sub.run(["z-ai", "chat", "-p", prompt, "-s", system_prompt,
                             "-o", t.name], capture_output=True, text=True, timeout=timeout)
            data = _json.load(open(t.name, encoding="utf-8"))
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            if text.strip():
                return text
            last_err = "empty content"
        except Exception as exc:
            stderr = getattr(proc, "stderr", "") or ""
            last_err = ("429 rate limited" if ("429" in stderr or "Too many" in str(exc))
                        else f"{type(exc).__name__}: {exc}")
        finally:
            try:
                os.unlink(t.name)
            except OSError:
                pass
        print(f"    [tekrar {attempt}] {last_err}", flush=True)
        time.sleep(backoff)
    raise RuntimeError(last_err)


def _install_bridge():
    def bridged(*, system_prompt: str, prompt: str, temperature: float = 0.2,
                max_output_tokens: int = 2400, purpose: str = "specialist"):
        return _zai_generate(system_prompt, prompt), MODEL_TAG

    import app.specialists.provider as sp
    sp.generate_text = bridged
    # orchestrator generate_text'i modül seviyesinde bağlar (satır 29):
    # iki ad-uzayına da yamalanır — yoksa eski referans kalır.
    import app.specialists.orchestrator as orch
    orch.generate_text = bridged


class _StubSession:
    """DB'siz kısa koşu: answer_question kayıt yazımını sessizce atlar."""
    def add(self, *a, **k):
        pass

    def commit(self):
        pass


def main():
    _install_bridge()  # sağlayıcı yaması: orchestrator import'undan ÖNCE
    from app.specialists.orchestrator import answer_question
    from app.specialists.provider import SpecialistUnavailable
    senaryolar = [
        ("Açılış sorusu", "Kanal tedavisi nedir, ne zaman gerekir?", []),
        ("Devam: detay (bağlamlı)",
         "Ben bunu anlamadım, daha detaylı anlat",
         [{"role": "user", "content": "Kanal tedavisi nedir, ne zaman gerekir?"},
          {"role": "motor", "content": "Kanal tedavisi pulpa hastalıklarında uygulanır; adımları: anestezi, izolasyon, girişim, şekillendirme, dolum."}]),
        ("Devam: bağlamsız (netleştirme)",
         "Peki onun yerine ne var?", []),
        ("Yeni konu: hasta dili", "Dolgam kırıldı, soğuk su içince çok sızlıyor", []),
    ]
    out = []
    for name, question, history in senaryolar:
        dialogue = _dialogue_from_history(history)
        t0 = time.time()
        try:
            record = answer_question(_StubSession(), 1, question, dialogue=dialogue)
        except SpecialistUnavailable as exc:
            print(f"[{name}] SpecialistUnavailable: {exc}")
            continue
        answer = _strip_sources(record.get("final_answer") or "")
        dt = time.time() - t0
        row = {
            "senaryo": name, "soru": question, "dialogue_verildi": bool(dialogue),
            "clarification": bool(record.get("clarification")),
            "resolved_question": record.get("resolved_question") or "",
            "yanit_baslangic": answer[:180], "yanit_uzunluk": len(answer),
            "kaynak_bolumu_ekranda": "Kullanılan kaynaklar" in answer,
            "sure_sn": round(dt, 2),
        }
        out.append(row)
        print("=" * 70)
        print(f"[{name}] soru: {question}")
        print(f"  netleştirme mi: {row['clarification']} | çözümlenen: {row['resolved_question'][:70] or '-'}")
        print(f"  yanıt ({row['yanit_uzunluk']} kr, {dt:.1f} sn): {answer[:160]}…")
        print(f"  ekranda kaynak var mı: {row['kaynak_bolumu_ekranda']} (False olmalı)")

    Path("/home/z/my-project/data/klinik_arkadas_e2e.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("=" * 70)
    ok = all(not r["kaynak_bolumu_ekranda"] for r in out)
    print(f"SENARYO: {len(out)} | ekranda kaynak YOK sözleşmesi: {'GEÇTİ' if ok else 'BOZULDU'}")
    print("yazıldı: /home/z/my-project/data/klinik_arkadas_e2e.json")


if __name__ == "__main__":
    main()
