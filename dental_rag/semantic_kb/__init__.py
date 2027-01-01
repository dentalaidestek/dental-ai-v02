# -*- coding: utf-8 -*-
"""dental_rag.semantic_kb — sahibin ~20.000 bilgisinin semantik işlenmiş hali.

Katmanlar:
  - store.py    : birleşik semantik depo (18.371 birim) + BM25 + varlık köprüleri
  - reasoner.py : klinik soru anlama (niyet + uzmanlık) ve yapılandırılmış cevap
  - motor.py    : GENEL MOTOR — tek boru hattı (desen→konsept→örgü→varlık)

Kurulum: python scripts/semantic_kb/build_semantic_kb.py (depoyu yeniden üretir)
"""
from .store import SemanticKB
from .reasoner import ClinicalReasoner, detect_intents, detect_specialties
from .motor import GeneralMotor

__all__ = ["SemanticKB", "ClinicalReasoner", "GeneralMotor",
           "detect_intents", "detect_specialties"]
