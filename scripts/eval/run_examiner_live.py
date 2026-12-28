#!/usr/bin/env python3
"""Sınayıcı CANLI faz — gerçek answer_question hattıyla uçtan uca ölçüm.

Repodaki üretim hattı DEĞİŞTİRİLMEZ; sağlayıcı köprüsü (generate_text)
sandbox GLM'ine (z-ai CLI) monkeypatch ile bağlanır. Cevap anahtarı
repodan okunmaz; yalnızca jüri karşılaştırmasında kullanılır.

Ölçülen (kullanıcı sorusu: "hepsine doğru yanıt geliyor mu?"):
- yanıt üretildi mi (0 cevapsız hedefi)
- altın kaynak taslaklarda mı (golden_src)
- yanıt kaynak gösteriyor mu (cited)
- altın metin terimlerinin yanıtta kapsanması (recall)
- backbone modu (llm | deterministic_fallback)
- gecikme
YANLIŞLAR examiner_learn fazına gap listesi olarak akar.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

REPO_ROOT = REPO
MODEL_TAG = "glm-4-plus"
CALL_LOG = os.path.join(REPO, "eval", "benchmark", "examiner", "live_calls.log")

os.environ["SPECIALIST_AGENTS_ENABLED"] = "1"
os.environ["SPECIALIST_BACKBONE_ENABLED"] = "1"
os.environ["SPECIALIST_PACK_ROOT"] = os.path.join(REPO_ROOT, "specialists_knowledge")

_log_lock = threading.Lock()
CALLS = Counter()

_START_LOCK = threading.Lock()
_LAST_CALL_T0 = [0.0]
MIN_CALL_GAP_S = 2.0
_BACKOFFS = (3, 10, 20, 35, 55, 80)


class SpecialistUnavailable(RuntimeError):
    pass


def zai_generate(system_prompt: str, prompt: str, *, timeout: int = 360) -> str:
    last_err = ""
    for attempt, backoff in enumerate(_BACKOFFS, 1):
        tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        tmp.close()
        proc = None
        try:
            with _START_LOCK:
                wait = MIN_CALL_GAP_S - (time.perf_counter() - _LAST_CALL_T0[0])
                if wait > 0:
                    time.sleep(wait)
                _LAST_CALL_T0[0] = time.perf_counter()
            t0 = time.perf_counter()
            proc = subprocess.run(
                ["z-ai", "chat", "-p", prompt, "-s", system_prompt, "-o", tmp.name],
                capture_output=True, text=True, timeout=timeout)
            dt = time.perf_counter() - t0
            data = json.load(open(tmp.name, encoding="utf-8"))
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            with _log_lock:
                CALLS["n"] += 1
                CALLS["ok"] += bool(text.strip())
                with open(CALL_LOG, "a", encoding="utf-8") as h:
                    h.write(json.dumps({"ok": bool(text.strip()), "sec": round(dt, 2)}) + "\n")
            if text.strip():
                return text
            last_err = "empty content"
        except Exception as exc:
            stderr = getattr(proc, "stderr", "") or ""
            last_err = "429 rate limited" if ("429" in stderr or "Too many requests" in str(exc)) \
                else f"{type(exc).__name__}: {exc}"
            with _log_lock:
                CALLS["fail"] += 1
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
        time.sleep(backoff * (1.5 if "429" in last_err else 1.0))
    raise SpecialistUnavailable(last_err)


def install_bridge() -> None:
    def bridged(*, system_prompt: str, prompt: str, temperature: float = 0.2,
                max_output_tokens: int = 2400, purpose: str = "specialist"):
        text = zai_generate(system_prompt, prompt)
        return text, MODEL_TAG

    import app.specialists.provider as sp
    import app.specialists.backbone as bb
    import app.specialists.orchestrator as orch
    import app.specialists.examiner as ex
    sp.generate_text = bridged
    bb.generate_text = bridged
    orch.generate_text = bridged
    ex.generate_text = bridged


class StubSession:
    def add(self, *a, **k):
        pass
    def commit(self):
        pass
    def rollback(self):
        pass


def unit_hash_raw(source_file, source_section, source_page, statement, details) -> str:
    raw = "|".join([source_file or "", source_section or "", str(source_page),
                    statement or "", details or ""])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


_WORD = None


def _tokens(text: str) -> set[str]:
    global _WORD
    import re
    if _WORD is None:
        _WORD = re.compile(r"[a-zçğıöşü0-9]+")
    return set(_WORD.findall((text or "").casefold()))


def recall(answer: str, golden: str) -> float:
    """Altın metnin anlamlı terimlerinin yanıtta kapsanma oranı."""
    stop = {"ve", "ile", "bir", "bu", "şu", "olarak", "için", "daha", "en", "olan",
            "olanları", "gibi", "veya", "ama", "fakat", "ancak", "yani",
            "the", "of", "in", "and", "a", "is", "are", "to", "or"}
    gt = {t for t in _tokens(golden) if len(t) > 3 and t not in stop}
    if not gt:
        return 0.0
    at = _tokens(answer)
    return sum(1 for t in gt if t in at) / len(gt)


def pick_sample(questions: list[dict], key: dict, n: int, seed: int) -> list[dict]:
    """Uzmanlık başına 1 + günlük-dil/typo ağırlıklı ek; n'e kadar."""
    import random
    rng = random.Random(seed)
    by_spec = defaultdict(list)
    for q in questions:
        if q["id"] in key:
            by_spec[q["specialty"]].append(q)
    picks: list[dict] = []
    # 1) rastgele uzmanlık sırasıyla, günlük-dil tercihli 1'er soru — n kotasına dek
    specs = sorted(by_spec)
    rng.shuffle(specs)
    for spec in specs:
        if len(picks) >= n:
            break
        daily = [q for q in by_spec[spec] if q.get("style") in ("colloquial", "typo", "case")]
        pool = daily if daily else by_spec[spec]
        picks.append(rng.choice(pool))
    # 2) kalan kota: typo/colloquial ağırlıklı rastgele
    remaining = n - len(picks)
    if remaining > 0:
        chosen_ids = {q["id"] for q in picks}
        all_daily = [q for spec in by_spec for q in by_spec[spec]
                     if q.get("style") in ("colloquial", "typo") and q["id"] not in chosen_ids]
        rng.shuffle(all_daily)
        picks.extend(all_daily[:remaining])
    return picks


def run_live(questions: list[dict], key: dict[str, dict], n: int, seed: int, out: str) -> None:
    install_bridge()
    from app.specialists.orchestrator import answer_question

    picks = pick_sample(questions, key, n, seed)
    print(f"canlı örneklem: {len(picks)} soru ({Counter(q.get('style') for q in picks)})")
    results: list[dict] = []

    def work(q: dict) -> dict:
        k = key[q["id"]]
        t0 = time.time()
        # HELD-OUT DISİPLİNİ (test_examiner_integrity): repoya yazılan satır kaydı
        # cevap anahtarı içeriği (expected_verbatim) veya tam yanıtı (final_answer)
        # TAŞIMAZ — yalnızca metrik alanları kalır. Satır bazlı tam detay gerekirse
        # --results-out ile repo DIŞINA yazılır (offline_results.json emsali, 784db1ae).
        row = {"id": q["id"], "specialty": q["specialty"], "style": q.get("style"),
               "form": q.get("form"), "question": q["question"][:200]}
        try:
            record = answer_question(StubSession(), owner_user_id=1, question=q["question"])
            dt = time.time() - t0
            drafts = record.get("drafts") or []
            # altın kaynak: dosya üçlüsü üzerinden eşleştir
            gsrc = k["source"]
            golden_in_drafts = any(
                d.get("sources") and any(
                    (s.get("file") or "").strip() == (gsrc.get("file") or "").strip()
                    for s in d["sources"])
                for d in drafts)
            final = record.get("final_answer") or ""
            row.update({
                "answered": True,
                "latency_s": round(dt, 1),
                "backbone_mode": (record.get("backbone") or {}).get("mode"),
                "routed": [t["specialty"] for t in record.get("routed") or []],
                "golden_src": golden_in_drafts,
                "cited": bool((record.get("final_answer") or "").count("Kullanılan kaynaklar")) or
                         any((gsrc.get("file") or "") in final for _ in [0]),
                "recall": round(recall(final, k["evidence_full"]), 4),
            })
        except Exception as exc:
            row.update({"answered": False, "error": f"{type(exc).__name__}: {exc}"[:200]})
        return row

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(work, q): q for q in picks}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                results.append(fut.result(timeout=600))
            except Exception as exc:
                results.append({"id": futs[fut]["id"], "answered": False,
                                "error": f"{type(exc).__name__}: {exc}"[:200]})
            done = sum(1 for r in results if r.get("answered"))
            print(f"  {i}/{len(picks)} — yanıt {done}", flush=True)

    answered = [r for r in results if r.get("answered")]
    metrics = {
        "n": len(results), "answered": len(answered),
        "golden_src_rate": round(sum(1 for r in answered if r["golden_src"]) / max(1, len(answered)), 4),
        "cited_rate": round(sum(1 for r in answered if r["cited"]) / max(1, len(answered)), 4),
        "recall_avg": round(sum(r["recall"] for r in answered) / max(1, len(answered)), 4),
        "latency_avg": round(sum(r["latency_s"] for r in answered) / max(1, len(answered)), 1),
        "mode_llm_rate": round(sum(1 for r in answered if r.get("backbone_mode") == "llm") / max(1, len(answered)), 4),
        "failures": [r["id"] for r in results if not r.get("answered")],
        "by_style": {},
    }
    for style in ("plain", "colloquial", "typo", "case", "verify", "detail"):
        rows = [r for r in answered if r.get("style") == style]
        if rows:
            metrics["by_style"][style] = {
                "n": len(rows),
                "golden_src": round(sum(1 for r in rows if r["golden_src"]) / len(rows), 4),
                "recall_avg": round(sum(r["recall"] for r in rows) / len(rows), 4),
            }
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"metrics": metrics, "results": results}, fh, ensure_ascii=False, indent=1)
    print(json.dumps(metrics, ensure_ascii=False, indent=1))
    print(f"yaz: {out}")
