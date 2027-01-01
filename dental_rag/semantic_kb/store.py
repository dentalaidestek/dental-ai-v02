# -*- coding: utf-8 -*-
"""Semantik bilgi tabanı — depo yükleme, BM25 erişimi, varlık köprüleri.

Sahibin ~20.000 bilgisinin (okul notu birimleri + LiteraDent kanıt kartları)
tek depoda birleştirilmiş halini yükler ve anlamsal erişim sağlar.
Başlık eşleştirmesi DEĞİL: sorgu, birimin İÇERİĞİ üzerinden puanlanır.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Iterable

_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------
# Türkçe normalizasyon
# --------------------------------------------------------------------------
_TR_LOWER_MAP = str.maketrans("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ", "abcçdefgğhıijklmnoöprsştuüvyz")
_TOKEN_RE = re.compile(r"[a-zçğıöşü0-9]+", re.IGNORECASE)

def norm_tr(s: str) -> str:
    return unicodedata.normalize("NFC", (s or "").translate(_TR_LOWER_MAP))

# --------------------------------------------------------------------------
# Hafif Türkçe stemmer — ek sondajı (agglutinatif dil, en uzun ek önce)
# "stomatiti"→"stomatit", "ilaçlar"→"ilaç", "amoksisilini"→"amoksisilin"
# --------------------------------------------------------------------------
_SUFFIXES = [
    "larımızdan", "lerimizden", "larından", "lerinden", "larımız", "lerimiz",
    "ları", "leri", "ların", "lerin", "ında", "inde", "unda", "ünde",
    "larındayken",
    "dır", "dir", "dur", "dür", "tır", "tir", "tur", "tür",
    "dan", "den", "tan", "ten", "nun", "nün", "nın", "nin", "un", "ün", "ın", "in",
    "mız", "miz", "umuz", "ümüz", "nız", "niz", "unuz", "ünüz",
    "sınız", "siniz", "larız", "leriz",
    "yor", "acak", "ecek", "mış", "miş", "muş", "müş",
    "mı", "mi", "mu", "mü", "sı", "si", "su", "sü",
    "lar", "ler", "la", "le",
    "da", "de", "ta", "te",
    "a", "e", "ı", "i", "u", "ü",
    "m", "n",
]

def _stem(w: str) -> str:
    for _ in range(2):  # en fazla iki ek katmanı
        for suf in _SUFFIXES:
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
    return w

def tokens(s: str) -> list[str]:
    return [_stem(t) for t in _TOKEN_RE.findall(norm_tr(s))]


def raw_tokens(s: str) -> list[str]:
    """KÖKLENMEMİŞ tokenler — yazım hatası eşleşmesi için (stemmer kısa
    bozuk kelimeleri parçalayabiliyor: 'paronsi'→'paro')."""
    return _TOKEN_RE.findall(norm_tr(s))

# Alan ağırlıkları — konu başlığı yardımcıdır, asıl ağırlık İÇERİKTE
FIELD_WEIGHT = {"statement": 3.0, "details": 2.0, "topic": 1.5, "subtopic": 1.0}

# Soru/işlev kelimeleri — niyet taşır, içerik taşımaz; BM25 puanlamasında çıkarılır.
# ("nasıl", "hangi", "nedir"... bunlar reasoner'da NİYET tespiti için kullanılır)
QUERY_STOP = {
    "nasıl", "hangi", "hangisi", "hangisinde", "hangilerinde", "nedir", "neden",
    "ne", "için", "ile", "mi", "mı", "mu", "mü", "edilir", "yapılır", "kullanılır",
    "verilir", "olur", "var", "yok", "denir", "olan", "olarak", "ve", "veya",
    "bir", "bu", "şu", "en", "daha", "çok", "az", "kadar", "göre", "mıdır",
    "midir", "ararsınız", "yaparım", "doktor",
}

# --------------------------------------------------------------------------
class SemanticKB:
    """Birleşik semantik bilgi deposu + BM25 erişimi + varlık köprüleri."""

    def __init__(self, data_dir: Path | None = None):
        data_dir = data_dir or _DIR
        self.units: list[dict] = []
        with gzip.open(data_dir / "semantic_units.jsonl.gz", "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    self.units.append(json.loads(line))
        with gzip.open(data_dir / "entities.json.gz", "rt", encoding="utf-8") as fh:
            self.entities = json.load(fh)
        self.stats = json.loads((data_dir / "stats.json").read_text(encoding="utf-8"))
        self._build_index()

    # ---- indeks ---------------------------------------------------------
    def _build_index(self) -> None:
        self.doc_tf: list[Counter] = []
        self.doc_len: list[float] = []
        df: Counter = Counter()
        for u in self.units:
            tf: Counter = Counter()
            for field, w in FIELD_WEIGHT.items():
                for t in tokens(u.get(field) or ""):
                    tf[t] += w
            self.doc_tf.append(tf)
            self.doc_len.append(sum(tf.values()))
            for t in tf:
                df[t] += 1
        n = max(len(self.units), 1)
        self.avg_len = sum(self.doc_len) / n
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        # varlık → birim ters köprüsü
        self.bridges_by_entity: dict[str, set[str]] = {}
        for b in self.entities["bridges"]:
            self.bridges_by_entity.setdefault(b["entity"], set()).add(b["unit"])
        self.drug_by_name = {norm_tr(d["name"]): d for d in self.entities["drugs"]}
        self.disease_by_name = {norm_tr(d["name"]): d for d in self.entities["diseases"]}

    # ---- BM256 arama -----------------------------------------------------
    def search(self, query: str, top_k: int = 8, specialty: str | None = None,
               role: str | None = None, corpus: str | None = None) -> list[tuple[dict, float]]:
        """İçerik tabanlı BM25 arama. Filtreler: uzmanlık / klinik rol / korpus."""
        q = {t for t in tokens(query) if t not in QUERY_STOP}
        if not q:
            q = set(tokens(query))  # soru yalnızca işlev kelimesiyse filtresiz dene
        if not q:
            return []
        k1, b = 1.4, 0.72
        scored: list[tuple[dict, float]] = []
        for i, u in enumerate(self.units):
            if specialty and u["specialty"] != specialty:
                continue
            if role and u["role"] != role:
                continue
            if corpus and u["corpus"] != corpus:
                continue
            tf = self.doc_tf[i]
            score = 0.0
            for t in q:
                if t not in tf:
                    continue
                idf = self.idf.get(t, 0.0)
                score += idf * (tf[t] * (k1 + 1)) / (tf[t] + k1 * (1 - b + b * self.doc_len[i] / self.avg_len))
            # sorgudaki varlık adı geçiyorsa bonus (kanıt köprüsü)
            for extra_field in ("drug_links", "disease_links"):
                for name in u.get(extra_field) or []:
                    if any(t in name for t in q):
                        score *= 1.15
            if score > 0:
                scored.append((u, score))
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]

    # ---- varlık sorguları -------------------------------------------------
    def drug(self, name: str) -> dict | None:
        return self.drug_by_name.get(norm_tr(name))

    def disease(self, name: str) -> dict | None:
        return self.disease_by_name.get(norm_tr(name))

    def entity_units(self, entity_name: str, top_k: int = 5) -> list[dict]:
        """Bir hastalık/ilaç adı geçen tüm birimler (varlık köprüsüyle)."""
        uids = self.bridges_by_entity.get(entity_name, set())
        out = [u for u in self.units if u["uid"] in uids]
        return out[:top_k]
