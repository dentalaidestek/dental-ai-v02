"""Türkçe duyarsız deterministic hashing embedding — hibrit retrieval katmanı.

Prompt madde ③ (AI-MOTOR 20, 2026-12-28): hibrit retrieval = sözcüksel örtüşme
(Türkçe katlamalı) + anlamsal embedding + çelişki tespiti + kaynak/sayfa
eşlemesi. Bu modül embedding tarafını sağlar.

Tasarım kuralları (ihlal edilemez):
- Sağlayıcı çağrısı YOK; model indirme YOK; tamamen deterministik.
  (Özellik karması blake2b ile yapılır — süreç başına tohumlanan yerleşik
  hash() KULLANILMAZ, çünkü aynı metin farklı süreçlerde farklı vektör verir.)
- Türkçe için karakter n-gramları: eklemeli dilde yazım farklılıkları
  ("floridasyonlu", "floridasyon") ve günlük yazım hataları ("tedvi"→"tedavi",
  "dis eti"→"diş eti") sözcük sınırlarını aşan örtüşmeyle yakalanır.
- Diakritik katlama routing/knowledge_pack ile AYNI tablodur (çğıöşü → cgiosu).
- L2 normalizasyon + sublinear TF (1+log tf): uzun birimler kısa birimleri
  ezmesin.
- numpy varsa matris araması (tek matvec, binlerce birimde ~1 ms/sorgu);
  yoksa seyrek ters-indeks yedeği aynı sonucu verir (sadece yavaş).

Vektör boyutu 512 sabittir; özellikler: katlanmış sözcük unigramları (uzunluk
>= 2), sözcük ikilileri ve 3-4 karakterli n-gramlar (n-gram penceresi sözcük
içinde + sözcük sınırlarında sıkıştırılmış metin üzerinde).
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import threading
from dataclasses import dataclass

DIM = 512
_WORD = re.compile(r"[a-z0-9]+")
_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")
_WORD_NGRAM_MIN = 3
_WORD_NGRAM_MAX = 4

try:  # numpy bilinçli olarak OPsiyonel: test ortamında da deterministik çalışır
    import numpy as _np
except Exception:  # pragma: no cover - numpy yoksa seyrek yedek
    _np = None


def fold(text: str) -> str:
    """routing._fold_ascii ile aynı katlama (çğıöşü -> cgiosu), harf küçültmeli."""
    return " ".join((text or "").casefold().split()).translate(_TURKISH_MAP)


def _fold_words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


def _feature_index(feature: str) -> int:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % DIM


def _text_features(text: str) -> dict[int, float]:
    """Metnin seyrek özellik vektörü (hashing trick, sublinear TF, L2 normlu)."""
    words = _fold_words(text)
    raw: dict[int, float] = {}
    tf: dict[str, int] = {}

    def bump(feature: str, count: int = 1) -> None:
        if not feature:
            return
        tf[feature] = tf.get(feature, 0) + count

    for word in words:
        if len(word) >= 2:
            bump("w:" + word)
    for left, right in zip(words, words[1:]):
        if len(left) >= 2 and len(right) >= 2:
            bump("b:" + left + "_" + right)
    # Karakter n-gramları: sözcükler birleşik dizide, pencere taşması için
    # sözcük sınırlarında boşluk bırakılır ("tedvi|tedavi" ortak 3-gram taşır).
    stream = " ".join(words)
    for size in range(_WORD_NGRAM_MIN, _WORD_NGRAM_MAX + 1):
        for start in range(0, max(0, len(stream) - size + 1)):
            bump("c:" + stream[start:start + size])
    for feature, count in tf.items():
        idx = _feature_index(feature)
        raw[idx] = raw.get(idx, 0.0) + 1.0 + math.log(count)
    norm = math.sqrt(sum(value * value for value in raw.values())) or 1.0
    return {idx: value / norm for idx, value in raw.items()}


def embed(text: str) -> dict[int, float]:
    """Sorgu/birim metninden L2-normalize seyrek vektör."""
    return _text_features(text)


def _dense(vector: dict[int, float]):
    if _np is None:
        return None
    array = _np.zeros(DIM, dtype=_np.float32)
    for idx, value in vector.items():
        array[idx] = value
    return array


def _cosine_sparse(left: dict[int, float], right: dict[int, float]) -> float:
    if len(left) > len(right):
        left, right = right, left
    return sum(weight * right.get(idx, 0.0) for idx, weight in left.items())


@dataclass
class EmbeddingIndex:
    """Bir uzmanlığın bilgi birimleri için hızlandırılmış benzerlik indeksi.

    items: indekslenmiş metinler (sıra korunur); similarities() çıktısı bu
    sırayla hizalıdır. numpy varsa yoğun matris, yoksa ters indeks.
    """

    items: list[str]
    matrix=None
    inverted: dict[int, list[tuple[int, float]]] | None = None

    def __post_init__(self) -> None:
        if self.inverted is None:
            self.inverted = {}
            vectors = [_text_features(text) for text in self.items]
            if _np is not None:
                self.matrix = _np.zeros((len(vectors), DIM), dtype=_np.float32)
                for row, vector in enumerate(vectors):
                    for idx, value in vector.items():
                        self.matrix[row, idx] = value
            else:  # pragma: no cover - seyrek yedek yolu
                for row, vector in enumerate(vectors):
                    for idx, value in vector.items():
                        self.inverted.setdefault(idx, []).append((row, value))

    def similarities(self, query: dict[int, float]) -> list[float]:
        """Sorgu vektörüyle tüm birimlerin kosinüs benzerliği (hizalı liste)."""
        if not self.items:
            return []
        if self.matrix is not None:
            qvec = _dense(query)
            sims = self.matrix @ qvec
            return sims.tolist()
        scores = [0.0] * len(self.items)  # pragma: no cover - seyrek yedek
        for idx, weight in query.items():
            for row, value in self.inverted.get(idx, ()):
                scores[row] += weight * value
        return scores


class _IndexCache:
    """(pakat kökü, uzmanlık) -> indeks; kök ya da liste değişince yeniden kurulur."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.entries: dict[tuple[str, str, int, str], EmbeddingIndex] = {}

    def get(self, pack_root: str, specialty: str, texts: list[str]) -> EmbeddingIndex:
        fingerprint = (pack_root, specialty, len(texts), texts[0][:64] if texts else "")
        with self.lock:
            cached = self.entries.get(fingerprint)
        if cached is not None:
            return cached
        index = EmbeddingIndex(texts)
        with self.lock:
            self.entries[fingerprint] = index
        return index

    def reset(self) -> None:
        with self.lock:
            self.entries.clear()


_CACHE = _IndexCache()


def reset_cache() -> None:
    """Test yardımcısı: paket kökü değişince (env/SPECIALIST_PACK_ROOT) çağrılır."""
    _CACHE.reset()


def semantic_weight() -> float:
    """Hibrit füzyon ağırlığı. 0 = hibrit kapalı (salt sözcüksel, kaçış kapağı).

    Varsayılan 1.6, 1000 soruluk kapalı sınavda ölçüldü (2026-12-28): 0.4/0.8/1.2/1.6/2.0
    taramasında strict_hit@12 0.839→0.862, hasta-dili 0.703→0.730, e2e 0.614→0.629;
    2.0'da hasta-dili kazanımı kaybolduğu için 1.6 seçildi. Ayrıntı:
    docs/specialist-agents/routing-retrieval-eval-20261227.md
    """
    raw = os.getenv("SPECIALIST_SEMANTIC_WEIGHT", "1.6")
    try:
        value = float(raw)
    except ValueError:
        value = 1.6
    return max(0.0, min(3.0, value))


def similarities_for(specialty: str, question: str, texts: list[str]) -> list[float]:
    """Paket önbelleği üzerinden hizalı benzerlik listesi (texts sırasıyla)."""
    if not texts:
        return []
    from app.specialists import knowledge_pack
    return _CACHE.get(knowledge_pack.pack_root(), specialty, texts).similarities(embed(question))
