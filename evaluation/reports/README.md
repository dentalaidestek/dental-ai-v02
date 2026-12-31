# Gerçek Sınav Sonuç Raporları

Kör test koşularının **sansürlü (_public) puanlama raporları** burada yayınlanır.
Bireysel resmî anahtar harfleri repo sürümünden çıkarılır
(`scripts/eval/publish_reports_public.py`); tam sürüm yalnız LOCAL
`work/exam_data/reports/` dizininde kalır.

Dosyalar:
- `dus_<tag>.scored_public.json` — DUS doğrulukları (mod/yıl/bölüm bazlı; ÖSYM çekirdek
  veya deneme havuzu), anahtarsız hata listesi
- `tyt_<tag>.scored_public.json` — TYT paragraf doğrulukları (mod/yıl/tür bazlı)
- `compare_<tag>.json` — havuz/koridor karşılaştırması

Koşu (deneme havuzu, anahtarlar elde):
```bash
python3 scripts/eval/run_dus_exam.py \
  --questions /home/z/my-project/work/exam_data/dus_deneme_records_LOCAL.jsonl \
  --keys /home/z/my-project/work/exam_data/answer_keys/dus_deneme_keys_LOCAL.jsonl \
  --modes llm_plain --limit 20 --pace 2 --tag deneme_faz1
python3 scripts/eval/publish_reports_public.py \
  /home/z/my-project/work/exam_data/reports/dus_deneme_faz1.scored.json
```

Koşu (ÖSYM çekirdek): anahtar koşu ortamında held-out
(`work/exam_data/answer_keys/dus_keys_LOCAL.jsonl` — ÖSYM PDF'lerinden
`scripts/derive_answer_keys.py` ile deterministik türetilir) — koşucu FAZ 2 dışında açmaz.
