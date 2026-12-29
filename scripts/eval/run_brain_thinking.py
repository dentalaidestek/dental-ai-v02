# -*- coding: utf-8 -*-
"""HİBRİT BEYİN KOŞUCUSU — deterministik düşünce izi + z-ai LLM (2026-12-29).

Sahip emri: "geliştir sistemi ... senin gibi düşünebilsin."
Pilot ölçüm (49 vaka, on_dusunme_tarzi_kaydi.md): serbest çağrışım (Mod A)
tam isabet %14.3; güven kalibrasyonu zayıf (hep 75-95).
Bu koşucu YENİ beyni ölçer: ClinicalThinkingEngine izi + LLM son karar.

Fazlar (checkpoint'li, kesintiye dayanıklı — aynı dosyayı yeniden koşunca
kalan vakalardan devam eder):
  1. think  — her vaka için deterministik düşünce izi (kanıt + güven bandı)
  2. answer — z-ai: vaka + iz → JSON {tani, aile, gerekçe, güven, eksik}
  3. gold   — PMID'den PubMed özeti çekilir → yayınlanmış TANI (gold) çıkarılır
              (README: "her kayıt PMID'sini taşıdığı için kaynaktan her zaman
               geri getirilebilir" — held-out anahtar repoya girmez, yalnızca
               kanıt zinciri olarak yeniden türetilir)
  4. judge  — model tanısı vs PubMed gold: TAM / AİLE / YANLIŞ (+güven kalibrasyonu)

Kullanım:
  python scripts/eval/run_brain_thinking.py --cases <cases_500.jsonl> \
      --out <sonuç.jsonl> [--limit N] [--start K] [--phase think|answer|gold|judge|report]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RESULTS_DIR = Path("/home/z/my-project/data/brain_thinking")
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PUBMED_EUTILS = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
                 "?db=pubmed&retmode=xml&id={pmid}")

SYSTEM_PROMPT = (
    "Sen deneyimli bir diş hekimisin. Elinde bir VAKA (hasta anlatımı + "
    "yapılandırılmış bulgular) ve sistemin deterministik DÜŞÜNCE İZİ (aday "
    "tanılar, kanıt birimleri, güven bandı, eksik bilgiler) var.\n"
    "KURALLAR:\n"
    "1. İzdeki ADAY İSİMLER yalnızca başlangıç noktasıdır ve SIRALI DEĞİL; "
    "vaka bulguları bir adayı desteklemiyorsa O ADAYI KESİNLİKLE İHMAL ET. "
    "Kararını KANIT BİRİMLERİ (kaynak metinler) ve kendi klinik muhakemenle "
    "ver. İzde olmayan tanı da önerebilirsin ama nedenini yaz.\n"
    "2. Güven bandını kanıtla uyumlu tut: kanıt zayıfsa güveni DÜŞÜK ver ve "
    "eksik bilgiyi açıkça listele (netleştirme soruları gibi).\n"
    "3. Yalnızca GEÇERLİ JSON döndür, başka hiçbir şey yazma:\n"
    '{"tani": "<en olası tanı>", "tani_ailesi": "<tanı ailesi/kategori>", '
    '"gerekce": "<2-3 cümle kanıtlı gerekçe>", "guven": <0-100>, '
    '"eksik_bilgi": ["<eksik/ayırt edici bilgi>", ...]}'
)


# --------------------------------------------------------------------------
def load_cases(path: Path, start: int, limit: int) -> list[dict]:
    cases = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return cases[start:start + limit] if limit else cases[start:]


def load_done(out_path: Path) -> set[str]:
    done = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    done.add(json.loads(line)["id"])
                except Exception:
                    continue
    return done


def append_jsonl(path: Path, obj: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")


# --------------------------------------------------------------------------
def zai_chat(prompt: str, system: str, out_file: Path, retries: int = 3) -> dict:
    """z-ai CLI üzerinden sohbet tamamlama; JSON çıktı döner."""
    import subprocess
    for attempt in range(1, retries + 1):
        r = subprocess.run(
            ["z-ai", "chat", "-p", prompt, "--system", system, "-o", str(out_file)],
            capture_output=True, text=True, timeout=180)
        if r.returncode == 0 and out_file.exists():
            try:
                data = json.loads(out_file.read_text(encoding="utf-8"))
                content = data["choices"][0]["message"]["content"]
                # JSON'u çıkar (```json ... ``` zarfına karşı dayanıklı)
                content = content.strip()
                if content.startswith("```"):
                    content = content.strip("`")
                    if content.lower().startswith("json"):
                        content = content[4:]
                s, e = content.find("{"), content.rfind("}")
                if s >= 0 and e > s:
                    return json.loads(content[s:e + 1])
            except Exception:
                pass
        time.sleep(3 * attempt)
    return {}


def pubmed_abstract(pmid: str, cache_dir: Path) -> str:
    """PubMed efetch ile özet XML'i; başlık+özet metnini döndürür."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / f"pmid_{pmid}.xml"
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    url = PUBMED_EUTILS.format(pmid=pmid)
    req = urllib.request.Request(url, headers={"User-Agent": "dentalai-eval/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode("utf-8", "replace")
            cache.write_text(text, encoding="utf-8")
            return text
        except (urllib.error.URLError, TimeoutError) as e:
            time.sleep(2 * (attempt + 1))
    return ""


def xml_text(xml: str) -> str:
    """PubMed XML'inden başlık + özet düz metni (etiketleri soyarak)."""
    import re
    title = re.search(r"<ArticleTitle>(.*?)</ArticleTitle>", xml, re.S)
    abstract = re.search(r"<Abstract>(.*?)</Abstract>", xml, re.S)
    parts = []
    if title:
        parts.append(re.sub(r"<[^>]+>", " ", title.group(1)))
    if abstract:
        parts.append(re.sub(r"<[^>]+>", " ", abstract.group(1)))
    return " ".join(parts)


# --------------------------------------------------------------------------
def phase_think(cases, out_path):
    from dental_rag.semantic_kb.thinking import ClinicalThinkingEngine
    done = load_done(out_path)
    eng = ClinicalThinkingEngine()
    n = 0
    for c in cases:
        if c["id"] in done:
            continue
        t0 = time.time()
        trace = eng.think(c["question"], c.get("input"))
        append_jsonl(out_path, {
            "id": c["id"], "trace": trace,
            "trace_render": eng.render_trace(trace),
            "think_s": round(time.time() - t0, 2),
        })
        n += 1
        print(f"think {c['id']} OK ({n})", flush=True)
    print(f"THINK FAZI: {n} yeni iz")


def phase_answer(cases, out_path, tmp: Path, mode: str = "trace"):
    """mode=trace → vaka + tam iz; kanit → kanıt-odaklı iz (hipotez listesiz);
    bare → yalnız vaka (kontrol)."""
    done: set[tuple[str, str]] = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    d = json.loads(line)
                    done.add((d["id"], d.get("mode", "trace")))
                except Exception:
                    continue
    trace_map = {}
    think_path = RESULTS_DIR / "think.jsonl"
    if think_path.exists():
        for line in think_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                trace_map[d["id"]] = d
    n = 0
    consec_fail = 0
    for c in cases:
        if (c["id"], mode) in done:
            continue
        prompt = (
            "VAKA:\n"
            + json.dumps({"question": c["question"], "patient": c.get("patient"),
                          "input": c.get("input")}, ensure_ascii=False, indent=1)
        )
        if mode in ("trace", "kanit"):
            tr = trace_map.get(c["id"])
            if tr is None:
                continue  # düşünce izi yoksa atla (önce think koş)
            if mode == "kanit" and "trace_render_kanit" in tr:
                prompt += "\n\nBİLGİ NOTLARI (deterministik, kaynaklı):\n" + tr["trace_render_kanit"]
            else:
                prompt += "\n\nDÜŞÜNCE İZİ (deterministik):\n" + tr["trace_render"]
        ans = zai_chat(prompt, SYSTEM_PROMPT, tmp / f"ans_{c['id']}_{mode}.json")
        if not ans:
            ans = {"tani": "", "hata": "LLM_JSON_ALINAMADI"}
        ans["id"] = c["id"]
        ans["mode"] = mode
        if mode in ("trace", "kanit"):
            ans["trace_top"] = trace_map[c["id"]]["trace"]["top_hypothesis"]
            ans["trace_conf"] = trace_map[c["id"]]["trace"]["steps"]["6_kalibrasyon"]["score"]
        append_jsonl(out_path, ans)
        n += 1
        if ans.get("hata"):
            consec_fail += 1
            if consec_fail >= 5:
                print("ARDIŞIK 5 BAŞARISIZLIK — kota/kanal sorunu; faz güvenli "
                      "noktada durduruldu (checkpoint korundu).", flush=True)
                return
        else:
            consec_fail = 0
        print(f"answer[{mode}] {c['id']}: {ans.get('tani', '?')[:60]}", flush=True)
    print(f"ANSWER FAZI [{mode}]: {n} yeni yanıt")


def phase_gold(cases, cache_dir: Path):
    n = 0
    for c in cases:
        pmid = (c.get("source") or {}).get("pmid")
        if not pmid:
            continue
        xml = pubmed_abstract(str(pmid), cache_dir)
        if xml:
            n += 1
    print(f"GOLD FAZI: {n} PubMed kaynağı hazır (önbellek: {cache_dir})")


def phase_judge(cases, out_path, tmp: Path):
    done: set[tuple[str, str]] = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    d = json.loads(line)
                    done.add((d["id"], d.get("mode", "trace")))
                except Exception:
                    continue
    ans_map = {}
    for line in (RESULTS_DIR / "answer.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            ans_map[(d["id"], d.get("mode", "trace"))] = d
    judge_sys = (
        "Sen tarafsız bir klinik jürüsün. MODELİN TANISI ile YAYINLANAN VAKA "
        "metnini karşılaştır. Yayınlarda tanı bazen 'X ile uyumlu', 'X olduğu "
        "düşünüldü' biçiminde geçer; model tanısı klinik eşdeğerse TAM say.\n"
        "Yalnızca GEÇERLİ JSON döndür:\n"
        '{"verdict": "TAM|AILE|YANLIS", "yayinli_tani": "<yayından okunan tanı>", '
        '"gerekce": "<tek cümle>"}'
    )
    n = 0
    for c in cases:
        for mode in ("trace", "kanit", "bare"):
            key = (c["id"], mode)
            if key in done or key not in ans_map:
                continue
            pmid = str((c.get("source") or {}).get("pmid", ""))
            xml = pubmed_abstract(pmid, RESULTS_DIR / "pubmed")
            if not xml:
                continue
            model = ans_map[key]
            prompt = (
                "MODEL TANISI: " + json.dumps(
                    {k: model.get(k) for k in ("tani", "tani_ailesi", "gerekce")},
                    ensure_ascii=False)
                + "\n\nYAYINLANAN VAKA (PubMed): " + xml_text(xml)[:3500]
            )
            v = zai_chat(prompt, judge_sys, tmp / f"judge_{mode}_{c['id']}.json")
            if not v:
                v = {"verdict": "YANLIS", "gerekce": "jüri JSON üretmedi"}
            v["id"] = c["id"]
            v["mode"] = mode
            v["model_tani"] = model.get("tani")
            v["model_guven"] = model.get("guven")
            v["trace_conf"] = model.get("trace_conf")
            append_jsonl(out_path, v)
            n += 1
            print(f"judge[{mode}] {c['id']}: {v['verdict']}", flush=True)
    print(f"JUDGE FAZI: {n} yeni değerlendirme")


def phase_report(cases):
    jpath = RESULTS_DIR / "judge.jsonl"
    verdicts = [json.loads(l) for l in jpath.read_text(encoding="utf-8").splitlines() if l.strip()] if jpath.exists() else []
    if not verdicts:
        print("Değerlendirme yok — önce judge fazı.")
        return
    rapor: dict = {"pilot_baz_mod_a_tam_pct": 14.3}
    for mode in ("trace", "kanit", "bare"):
        mv = [v for v in verdicts if v.get("mode", "trace") == mode]
        if not mv:
            continue
        n = len(mv)
        tam = sum(1 for v in mv if v.get("verdict") == "TAM")
        aile = sum(1 for v in mv if v.get("verdict") == "AILE")
        guv_dogru = [v["model_guven"] for v in mv
                     if v.get("verdict") == "TAM" and isinstance(v.get("model_guven"), (int, float))]
        guv_yanlis = [v["model_guven"] for v in mv
                      if v.get("verdict") == "YANLIS" and isinstance(v.get("model_guven"), (int, float))]
        rapor[mode] = {
            "n": n, "tam": tam, "tam_pct": round(100 * tam / n, 1),
            "aile": aile, "aile_pct": round(100 * aile / n, 1),
            "tam_arti_aile_pct": round(100 * (tam + aile) / n, 1),
            "ort_guven_dogruda": round(sum(guv_dogru) / len(guv_dogru), 1) if guv_dogru else None,
            "ort_guven_yanlista": round(sum(guv_yanlis) / len(guv_yanlis), 1) if guv_yanlis else None,
        }
    if "trace" in rapor and "bare" in rapor:
        rapor["iz_marjinal_katki_tam_pct"] = round(
            rapor["trace"]["tam_pct"] - rapor["bare"]["tam_pct"], 1)
    (RESULTS_DIR / "report.json").write_text(
        json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rapor, ensure_ascii=False, indent=1))


# --------------------------------------------------------------------------
def main():
    global RESULTS_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="/home/z/my-project/data/cases_500.jsonl")
    ap.add_argument("--out-dir", default=str(RESULTS_DIR))
    ap.add_argument("--phase", default="all",
                    choices=["all", "think", "answer", "gold", "judge", "report"])
    ap.add_argument("--mode", default="trace", choices=["trace", "kanit", "bare"],
                    help="answer fazı: trace=vaka+tam iz, kanit=kanıt-odaklı iz (hipotez listesiz), bare=yalnız vaka (kontrol)")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    RESULTS_DIR = Path(args.out_dir)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RESULTS_DIR / "tmp"
    tmp.mkdir(exist_ok=True)
    cases = load_cases(Path(args.cases), args.start, args.limit)

    if args.phase in ("all", "think"):
        phase_think(cases, RESULTS_DIR / "think.jsonl")
    if args.phase in ("all", "answer"):
        phase_answer(cases, RESULTS_DIR / "answer.jsonl", tmp, mode=args.mode)
    if args.phase in ("all", "gold"):
        phase_gold(cases, RESULTS_DIR / "pubmed")
    if args.phase in ("all", "judge"):
        phase_judge(cases, RESULTS_DIR / "judge.jsonl", tmp)
    if args.phase in ("all", "report"):
        phase_report(cases)


if __name__ == "__main__":
    main()
