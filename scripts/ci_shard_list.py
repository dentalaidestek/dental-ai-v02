#!/usr/bin/env python3
"""CI shard listesi: tests/ altındaki test_*.py'yi deterministik N parçaya böler.

Kullanım: python scripts/ci_shard_list.py <shard_no 1..N> <N>
Çıktı: o shard'ın koşacağı boşlukla ayrılmış test dosyası listesi.

Arka plan: vision48-ci application-regressions job'ı tek runner'da tüm süiteyi
koşturuyordu; hosted runner bellek/CPU baskısıyla ~56 dakikada bağlantıyı
kaybediyordu ("lost communication" — 3 Aralık'tan beri her koşum kırmızı).
Job 4 shard'a bölündü; her shard ayrı runner'da yalnızca kendi dosyalarını
koşar. Listeler deterministiktir: aynı commit'te her shard her zaman aynı
dosyaları alır, böylece shard bazlı tekrar koşumlar tutarlıdır.
"""
import sys
from pathlib import Path

# yml'deki eski --ignore setiyle aynı: retired ağır akademik benchmark'lar
# ayrı Academic iş akışına aittir.
IGNORE = {
    "tests/academic_v2/test_intent_benchmark_15k.py",
    "tests/academic_v2/test_intent_holdout_20k.py",
    "tests/academic_v2/test_intent_combined_35k.py",
    "tests/academic_v2/test_utility_holdout_50k.py",
    "tests/academic_v2/test_past_question_note_holdout_89k.py",
    "tests/academic_v2/test_retrieval_training_corpus.py",
}


def main() -> None:
    shard, total = int(sys.argv[1]), int(sys.argv[2])
    if not (1 <= shard <= total):
        raise SystemExit(f"shard must be in 1..{total}")
    files = sorted(
        p.as_posix()
        for p in Path("tests").rglob("test_*.py")
        if p.as_posix() not in IGNORE
    )
    picked = [f for i, f in enumerate(files) if i % total == shard - 1]
    print(" ".join(picked))


if __name__ == "__main__":
    main()
