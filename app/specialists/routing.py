"""Deterministic specialty routing: zero-provider signals first.

Mevcut altyapı sinyalleri birleştirilir (ikinci kopya kurulmaz):
- app.dental_semantics.analyze_dental_text  (kavram grafi düğümleri + uzmanlık özellikleri)
- app.dental_knowledge_graph.matched_nodes  (düğüm -> uzmanlık eşlemesi)
- app.specialists.registry anahtar kelime paketleri
- specialists_knowledge/topic_inventory.json konu/başlık terimleri (belirgin terim sinyali)
- specialists_knowledge/literadent_references/hastalik_dizini.json — HASTALIK ADI
  sinyali (2026-12-28, surgical_disease kök-neden düzeltmesi): soruda geçen
  hastalık adı, o hastalığın LiteraDENT PMID'lerinin bağlı olduğu uzmanlıklara
  belirginlik bölmeli sinyal verir; 2.114/2.114 hastalığın PMID'i referans
  birimlerine bağlıdır (ölçüm: routing-retrieval-eval dokümanı §8).
- dental_rag.classify_specialties (varsa; bağımsız modül, opsiyonel import)

Amaç: soruyu SADECE gereken uzman ajanlara götürmek (maliyet/latency kontrolü).
Belirsizse en yüksek sinyalli ajan + işbirlikçileri seçilir; hiç sinyal yoksa
genel diş hekimliği ajanı devreye girer; hiçbir soru sahipsiz kalmaz.

Typo toleransı (2026-12-27 ölçüm bulgusu): retrieval katmanı diakritik katlama
yapıyordu ama routing YAPMIYORDU — 'typo' stilli sorularda (Türkçe karakter
kaybı, örn. 'dis eti kanamasi') anahtar kelimeler eşleşmiyor, yönlendirme
sıfırlanıyordu. Artık iki taraf da aynı katlamayla (çğıöşü -> cgiosu)
normallenir; konu-terim sinyali de başlık tabanlı deterministik yönlendirmeyi
güçlendirir (provider çağrısı yine YOKTUR).
"""
from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field

from app.specialists.registry import SPECIALTIES, SpecialtySpec

_WORD = re.compile(r"[a-zçğıöşü0-9\-.:]+")
_TURKISH_MAP = str.maketrans("çğıöşü", "cgiosu")

# Konu-terim sinyali için başlık-yapı sözcükleri: her uzmanlıkta geçen ders/klasör
# başlığı kalıpları — belirginlik filtresinden geçse bile gürültü yapmasınlar.
# 2026-12-28: 'tanim' tekil formu eklendi — 'Tanım konusunu açıklayın' gibi
# bağlamsız sorular 'tanimlar' çoğul filtresinden kaçıp yanlış uzmanlığa sinyal
# taşıyordu (surgical_disease analizi, §8).
_TITLE_STRUCTURAL_WORDS = frozenset(
    "temel kavram kavramlar genel giris onemli ozet bolum bolumler konu konular "
    "sinif ders dersler notlar notu notlari sunum sunumlar vize final cikmis "
    "cinuncu birinci ikinci dorduncu besinci hoca hocaya hocanin aralik odev "
    "tanim tanimlar tanimlandirma girisler kapsaminda hakkinda ile ilgili olarak "
    "sendrom sendromu sendromlar sendromlari kapsar olusan sebebiyle dogru bilgi "
    # 2027-01-01 anlama-katmani bulgusu: konusma dilinde zaman/zamir/soru ve yas
    # sozcukleri konu-terimi sinyaline gurultu tasiyordu ('yildir', 'haftada',
    # 'nelerdir', 'kirk', 'bana', 'tavsiye' -> yanlis uzmanlik). Bunlar sinyal
    # KURAMAZ; belirti sinyali dental_rag.understanding katmanindan gelir.
    "yildir yildirdir haftada aydir gundur suren suruyor nelerdir nedir nasil "
    "hangi neden kimler kadar bana sana tavsiye ederim oneririm "
    "kirk kirkbes elli otuz yirmi altmis yetmis hasta hastam hastanin "
    "erkek kadin cocuk tarif ikinci trimester birinci ucuncu".split())
_TOPIC_TERM_MIN_LEN = 5
_TOPIC_TERM_MAX_SPECIALTIES = 3
# Önbellek: (paket kökü, indeks) — kök değişirse (test/SPECIALIST_PACK_ROOT)
# eski indeks asla kullanılmaz, yeniden kurulur.
_TOPIC_TERM_CACHE: tuple[str, dict] | None = None
_TOPIC_TERM_LOCK = threading.Lock()

# Hastalık-adı sinyali (2026-12-28): LiteraDENT hastalık dizinindeki adlar
# soruda geçtiğinde o hastalığın PMID'lerinin bağlı olduğu uzmanlıklara sinyal.
# Tamamı deterministik; dosya yoksa sinyal sessizce atlanır (hata değil).
_DISEASE_NAME_CACHE: tuple[str, dict, dict] | None = None
_DISEASE_NAME_LOCK = threading.Lock()

# Kavram paketi anahtarları -> ajan anahtarları (registry sahipliğinden türetilir).
_CONCEPT_TO_AGENT: dict[str, str] = {}
for _agent_key, _spec in SPECIALTIES.items():
    for _concept_key in _spec.concept_keys:
        _CONCEPT_TO_AGENT.setdefault(_concept_key, _agent_key)


def _fold(text: str) -> str:
    return " ".join((text or "").casefold().split())


def _fold_ascii(text: str) -> str:
    """Diakritik katlamalı metin: 'Diş Eti Kanaması' -> 'dis eti kanamasi'."""
    return _fold(text).translate(_TURKISH_MAP)


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(_fold_ascii(text)))


@dataclass
class RouteTarget:
    specialty: str
    label: str
    score: float
    reasons: list[str] = field(default_factory=list)


@dataclass
class RouteDecision:
    primary: str
    targets: tuple[RouteTarget, ...]
    multi: bool


def _graph_specialties(query: str) -> dict[str, int]:
    """Kavram grafi düğümlerinden uzmanlık sinyali (provider çağrısız)."""
    scores: dict[str, int] = {}
    try:
        from app.dental_semantics import analyze_dental_text
        features = analyze_dental_text(_fold(query))
        for specialty in getattr(features, "specialties", ()) or ():
            agent_key = _CONCEPT_TO_AGENT.get(specialty)
            if agent_key:
                scores[agent_key] = scores.get(agent_key, 0) + 3
        node_ids = getattr(features, "node_ids", ()) or ()
        if node_ids:
            try:
                from app.dental_knowledge_graph import matched_nodes
                for node in matched_nodes(query):
                    raw = getattr(node, "specialty", "") or ""
                    agent_key = raw if raw in SPECIALTIES else _CONCEPT_TO_AGENT.get(raw)
                    if agent_key:
                        scores[agent_key] = scores.get(agent_key, 0) + 2
            except Exception:
                pass
    except Exception:
        pass
    return scores


def _keyword_scores(query: str) -> dict[str, tuple[int, list[str]]]:
    folded = _fold_ascii(query)
    tokens = _tokens(query)
    result: dict[str, tuple[int, list[str]]] = {}
    for key, spec in SPECIALTIES.items():
        hits: list[str] = []
        for keyword in spec.keywords:
            needle = keyword.strip().casefold().translate(_TURKISH_MAP)
            if not needle:
                continue
            if " " in needle or len(needle) > 5:
                if needle in folded:
                    hits.append(keyword)
            elif needle in tokens:
                hits.append(keyword)
        if hits:
            result[key] = (min(len(hits), 4), hits[:6])
    return result


def _load_topic_term_index() -> dict[str, dict[str, float]]:
    """Konu envanterinden belirgin terim -> uzmanlık ağırlıkları (tembel, önbellekli).

    topic_inventory.json yoksa boş döner (sinyal sessizce atlanır; hata değil).
    Terim yalnız ≤ _TOPIC_TERM_MAX_SPECIALTIES uzmanlıkta geçiyorsa 'belirgin' sayılır
    ve ağırlığı 1/uzmanlık_sayısıdır; başlık-yapı sözcükleri hariç tutulur.
    """
    global _TOPIC_TERM_CACHE
    from app.specialists import knowledge_pack
    root = knowledge_pack.pack_root()
    with _TOPIC_TERM_LOCK:
        if _TOPIC_TERM_CACHE is not None and _TOPIC_TERM_CACHE[0] == root:
            return _TOPIC_TERM_CACHE[1]
        index: dict[str, dict[str, float]] = {}
        try:
            path = os.path.join(root, "topic_inventory.json")
            with open(path, encoding="utf-8") as handle:
                rows = json.load(handle)
        except (OSError, ValueError):
            rows = []
        counts: dict[str, dict[str, int]] = {}
        for row in rows if isinstance(rows, list) else []:
            spec_key = row.get("specialty") or ""
            if spec_key not in SPECIALTIES or spec_key == "general_dentistry":
                continue
            text = " ".join([str(row.get("topic") or ""), str(row.get("subtopic") or ""),
                             str(row.get("subject") or "")])
            for token in _tokens(text):
                if len(token) < _TOPIC_TERM_MIN_LEN or token in _TITLE_STRUCTURAL_WORDS:
                    continue
                counts.setdefault(token, {}).setdefault(spec_key, 0)
                counts[token][spec_key] += 1
        for token, per_spec in counts.items():
            if len(per_spec) > _TOPIC_TERM_MAX_SPECIALTIES:
                continue
            weight = 1.0 / len(per_spec)
            index[token] = {spec: weight * min(cnt, 3) for spec, cnt in per_spec.items()}
        _TOPIC_TERM_CACHE = (root, index)
        return index


def reset_topic_term_cache() -> None:
    """Test yardımcısı: envanter değişince/kök değişince indeksi yeniden kurar."""
    global _TOPIC_TERM_CACHE
    with _TOPIC_TERM_LOCK:
        _TOPIC_TERM_CACHE = None


def _topic_term_scores(query: str) -> dict[str, tuple[float, list[str]]]:
    """Başlık tabanlı belirgin terim sinyali (provider çağrısız, deterministik)."""
    index = _load_topic_term_index()
    if not index:
        return {}
    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for token in _tokens(query):
        per_spec = index.get(token)
        if not per_spec:
            continue
        for spec, weight in per_spec.items():
            scores[spec] = scores.get(spec, 0.0) + weight
            hits.setdefault(spec, []).append(token)
    result: dict[str, tuple[float, list[str]]] = {}
    for spec, total in scores.items():
        result[spec] = (min(total, 6.0), hits[spec][:4])
    return result


def _disease_name_parts(name: str) -> set[str]:
    """Hastalık adından sinyal taşıyan katlanmış parçalar.

    'ANUG — Akut Nekrotizan Ülseratif Gingivitis' → {'anug', 'akut nekrotizan
    ulseratif gingivitis'}; 'Adenomatoid Odontojenik Tümör (AOT)' → dış ad +
    'aot' kısaltması parantez içinden ayrı parça olarak çıkar. Tek kelimelik
    parçalar için ≥5 karakter (tamamı büyük harfli kısaltmalarda ≥4); çok
    kelimeli parçalar alt dizi olarak aranır.

    2027-01-01 anlama-katmanı bulgusu: demografik/generic adlar ('erkek',
    'kadin'...) hastalık dizininden sinyal taşıyordu — tek heceli/tek
    kelimelik GENERIC parçalar ≥6 karakter şartıyla elenir.
    """
    parts: set[str] = set()
    raw = str(name or "").strip()
    if not raw:
        return parts

    def _consider(chunk: str, *, abbreviation: bool = False) -> None:
        chunk = chunk.strip(" ()[]—–-").strip()
        if not chunk:
            return
        folded = _fold_ascii(chunk)
        if " " in folded:
            if len(folded) >= 9:
                parts.add(folded)
        elif (len(folded) >= 3 and chunk.isupper() and abbreviation) \
                or (len(folded) >= 6 or (len(folded) >= 4 and chunk.isupper())):
            parts.add(folded)

    # Parantez içi (kısaltma/eş ad) ayrı parça olarak değerlendirilir; 3 harfli
    # kısaltmalar (AOT, AKS…) yalnız tamamı büyükse kabul edilir.
    for inner in re.findall(r"\(([^)]{2,40})\)", raw):
        _consider(inner, abbreviation=True)
    stripped = re.sub(r"\s*\([^)]{2,40}\)", " ", raw)
    for chunk in re.split(r"\s+[—–\-]\s+", stripped):
        _consider(chunk)
    return parts


def _load_disease_name_index() -> tuple[dict[str, dict[str, float]], dict[int, set[str]]]:
    """Hastalık adı parçası → {uzmanlık: ağırlık} indeksi (tembel, önbellekli).

    Zincir: hastalik_dizini.jsonl 'kayit' (ad) + 'kaynaklar[].pmid' →
    units_references.jsonl 'subtopic=PMID<pid>' → uzmanlıklar. Bir hastalığın
    PMID'leri S uzmanlığa bağlıysa her uzmanlığa 2.0/|S| ağırlık verilir
    (belirginlik bölmesi; konu-terim sinyaliyle aynı ilke). Dosya yoksa
    (indeks, {}) döner — sinyal sessizce atlanır, hata değildir.
    """
    global _DISEASE_NAME_CACHE
    import glob as _glob
    from app.specialists import knowledge_pack
    root = knowledge_pack.pack_root()
    with _DISEASE_NAME_LOCK:
        if _DISEASE_NAME_CACHE is not None and _DISEASE_NAME_CACHE[0] == root:
            return _DISEASE_NAME_CACHE[1], _DISEASE_NAME_CACHE[2]
        pmid_spec: dict[int, set[str]] = {}
        for path in _glob.glob(os.path.join(root, "specialties", "*", "units_references.jsonl")):
            spec_key = os.path.basename(os.path.dirname(path))
            if spec_key not in SPECIALTIES:
                continue
            try:
                with open(path, encoding="utf-8") as handle:
                    for line in handle:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            row = json.loads(line)
                        except ValueError:
                            continue
                        match = re.match(r"PMID(\d+)", str(row.get("subtopic") or ""))
                        if match:
                            pmid_spec.setdefault(int(match.group(1)), set()).add(spec_key)
            except OSError:
                continue
        index: dict[str, dict[str, float]] = {}
        try:
            with open(os.path.join(root, "literadent_references", "hastalik_dizini.jsonl"),
                      encoding="utf-8") as handle:
                diseases = [json.loads(line) for line in handle if line.strip()]
        except (OSError, ValueError):
            diseases = []
        for row in diseases:
            specs: set[str] = set()
            for source in row.get("kaynaklar") or ():
                pmid = (source or {}).get("pmid")
                if isinstance(pmid, int):
                    specs |= pmid_spec.get(pmid, set())
            specs = {s for s in specs if s in SPECIALTIES and s != "general_dentistry"}
            if not specs:
                continue
            weight = 2.0 / len(specs)
            for part in _disease_name_parts(str(row.get("kayit") or "")):
                per = index.setdefault(part, {})
                for spec in specs:
                    per[spec] = per.get(spec, 0.0) + weight
        _DISEASE_NAME_CACHE = (root, index, pmid_spec)
        return index, pmid_spec


def reset_disease_name_cache() -> None:
    """Test yardımcısı: paket kökü değişince hastalık indeksini yeniden kurar."""
    global _DISEASE_NAME_CACHE
    with _DISEASE_NAME_LOCK:
        _DISEASE_NAME_CACHE = None


def _disease_name_scores(query: str) -> dict[str, tuple[float, list[str]]]:
    """Soruda geçen hastalık adlarından uzmanlık sinyali (deterministik)."""
    index, _pmid_spec = _load_disease_name_index()
    if not index:
        return {}
    padded = " " + _fold_ascii(query) + " "
    tokens = _tokens(query)
    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for part, per_spec in index.items():
        if " " in part:
            # Kelime-baş sınırlı alt dizi: parça sorguda bir kelime dizisinin
            # başında yer alıyorsa eşleşir (sonrası boşluk/noktalama olabilir).
            matched = (" " + part) in padded
        else:
            matched = part in tokens
        if not matched:
            continue
        for spec, weight in per_spec.items():
            scores[spec] = scores.get(spec, 0.0) + weight
            hits.setdefault(spec, []).append(part[:28])
    return {spec: (min(total, 4.0), hits.get(spec, ())[:3])
            for spec, total in scores.items()}


def _clinical_router_scores(query: str) -> dict[str, int]:
    """dental_rag bağımsız klinik router'ı (opsiyonel; import edilemezse atlanır)."""
    try:
        from dental_rag.specialty_router import classify_specialties
        ranked = classify_specialties(clinical_notes=query, top_k=5)
        items = ranked.get("ranked") or ranked.get("specialties") or []
        scores: dict[str, int] = {}
        for item in items:
            key = item.get("specialty") or item.get("key") or ""
            score = float(item.get("score") or 0)
            if key in SPECIALTIES and score > 0:
                scores[key] = scores.get(key, 0) + min(int(score), 3)
        return scores
    except Exception:
        return {}


def _learned_aliases() -> dict[str, tuple[str, str]]:
    """qa_learning ledger'ından öğrenilen ifade→uzmanlık eşlemeleri.

    Ledger evaluation/ai_motor_shadow/learning/routing_aliases.json dosyasında
    durur; motor her soruda yeniden okur (dosya yoksa boş — sessiz geçer).
    Bu, YANLIŞ CEVAPLARDAN ÖĞRENEN kapalı döngünün okuma ucudur.
    """
    global _ALIAS_CACHE
    import json as _json
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), 'evaluation', 'ai_motor_shadow',
        'learning', 'routing_aliases.json')
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        _ALIAS_CACHE = (None, {})
        return {}
    if _ALIAS_CACHE and _ALIAS_CACHE[0] == mtime:
        return _ALIAS_CACHE[1]
    try:
        data = _json.loads(open(path, encoding='utf-8').read())
        aliases = {k: (v['uzmanlik'], v.get('kaynak', ''))
                   for k, v in data.get('eslemeler', {}).items()}
    except (OSError, ValueError, KeyError, TypeError):
        aliases = {}
    _ALIAS_CACHE = (mtime, aliases)
    return aliases


_ALIAS_CACHE: tuple[float | None, dict] | None = None


def route_question(question: str, *, max_targets: int = 3, min_score: float = 1.0,
                   symptom_signals: dict[str, float] | None = None) -> RouteDecision:
    """Soruyu uzmanlıklara yönlendir. Provider çağrısı yapılmaz.

    symptom_signals (opsiyonel): motorun kendi anlama katmanının
    (dental_rag.understanding) belirti sinyalleri — uzmanlık→ağırlık.
    Verilirse konu-terimi sinyaliyle aynı kademede birleşir; verilmezse
    davranış öncekiyle birebir aynıdır (geriye dönük uyumluluk).
    """
    query = (question or "").strip()
    if not query:
        return RouteDecision("general_dentistry", (RouteTarget(
            "general_dentistry", SPECIALTIES["general_dentistry"].label, 1.0,
            ["boş soru"]), ), False)

    totals: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    for specialty, score in _graph_specialties(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 1.5
        reasons.setdefault(specialty, []).append(f"kavram grafi sinyali (x{score})")

    for specialty, (score, hits) in _keyword_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 2.0
        reasons.setdefault(specialty, []).append("anahtar: " + ", ".join(hits[:3]))

    for specialty, (score, terms) in _topic_term_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 1.2
        reasons.setdefault(specialty, []).append("konu terimi: " + ", ".join(terms))

    for specialty, (score, names) in _disease_name_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 1.5
        reasons.setdefault(specialty, []).append("hastalık adı: " + ", ".join(names))

    for specialty, score in _clinical_router_scores(query).items():
        totals[specialty] = totals.get(specialty, 0.0) + score * 0.5
        reasons.setdefault(specialty, []).append("klinik router sinyali")

    # MOTORUN ANLAMA KATMANI (2027-01-01): belirti sinyali — depo verisinden
    # üretilen symptom_specialty.json üzerinden; sesli muayene ve vaka
    # girdilerinde 'diş sallanıyor' gibi konuşma dili ifadeleri artık gerçek
    # uzmanlık sinyali taşır (önce: 'yıldır/cenedeki' gibi parazit terimler).
    if symptom_signals:
        for specialty, weight in sorted(symptom_signals.items(),
                                        key=lambda kv: -kv[1]):
            if weight < 0.15:
                continue
            totals[specialty] = totals.get(specialty, 0.0) + weight * 4.0
            reasons.setdefault(specialty, []).append(
                "belirti sinyali (anlama katmanı): %.2f" % weight)

    # ÖĞRENİLEN EŞLEMELER (2027-01-01, qa_learning ledger): yanlış cevaplardan
    # öğrenilen ifade→uzmanlık düzeltmeleri; en yüksek kademede uygulanır.
    for needle, (spec, _origin) in _learned_aliases().items():
        if needle and needle in _fold_ascii(query):
            totals[spec] = totals.get(spec, 0.0) + 10.0
            reasons.setdefault(spec, []).append("öğrenilen eşleme: '%s'" % needle)

    # Tek kelimelik çok genel sorularda kelime paketleri aşırı tetiklenmesin:
    # birden çok uzmanlık doğal olarak daha yüksek skor alır.
    ordered = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    targets: list[RouteTarget] = []
    for specialty, score in ordered:
        if score < min_score:
            break
        spec: SpecialtySpec = SPECIALTIES[specialty]
        targets.append(RouteTarget(specialty, spec.label, score,
                                   reasons.get(specialty, [])[:4]))
        if len(targets) >= max_targets:
            break
    if not targets:
        targets.append(RouteTarget("general_dentistry",
                                   SPECIALTIES["general_dentistry"].label, 1.0,
                                   ["net uzmanlık sinyali yok"]))
    primary = targets[0].specialty
    # İşbirlikçi ajan ciddi sinyal aldıysa listeye ekle (ör. endo+restoratif vaka).
    for extra in SPECIALTIES[primary].collaborators:
        if len(targets) >= max_targets:
            break
        if all(t.specialty != extra for t in targets) and totals.get(extra, 0) >= 2.0:
            targets.append(RouteTarget(extra, SPECIALTIES[extra].label,
                                       totals[extra], reasons.get(extra, ["işbirlikçi sinyali"])[:3]))
    return RouteDecision(primary, tuple(targets), len(targets) > 1)
