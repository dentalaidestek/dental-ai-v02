from __future__ import annotations

"""Entegrasyon motoru — mevcut Vision48 motorlarını tek pakette birleştirir.

Bu motor yeni bir dedektör DEĞİLDİR. `pipeline.analyze_panorama` çıktısındaki
yayınlamış bulgular, helper sinyalleri ve diş segmentasyonu üzerinden:

1. Her bulgu için `gorunum_kutuphanesi` ile görünüm şekli kıyası yapar
   ("en ince ayrıntısına kadar bilen görsel analiz; örnek paternlerle kıyas"),
2. `bitisik_motoru` ile birlikte-görülme analizi çalıştırır: yerel kanıt
   varsa bitişik adaylar, yoksa (yalnız YUKSEK öncelik) izleme listesi,
3. Bulgu + aday + izleme kayıtlarını FDI diş bazında birleştirir,
4. Klinisyene okunur Türkçe özet üretir.

Fail-safe politikası (testlerle sabitlenmiştir):
- Kaynak sonuç dict'i ASLA değiştirilmez; her şey kopya üzerinden kurulur.
- Kaynak `findings` listesi içerik ve sıra korunarak aynen taşınır.
- Güven skorları eklenmez/toplanmaz/değiştirilmez.
- Bitişik adaylar `candidate_only=True, display_eligible=False` taşınır;
  izleme listesi bulgu değildir.
- Katalog dışı `finding_code` görürse tahmin yapmaz: kaydı `bilinmeyen_kayitlar`
  içinde denetim için ayırır ve diğer bulguları işlemeye devam eder.
"""

import copy
from collections import defaultdict

from vision_service.motors.bitisik_motoru import bitisik_bulgu_analizi
from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.motors.gorunum_kutuphanesi import gorunum_kiyasi

ENTEGRE_MOTOR = "entegrasyon_motoru_v1"

POLITIKA = {
    "kaynak_sonuc_degistirilmedi": True,
    "kaynak_bulgular_aynen_korunur": True,
    "guven_skoru_eklenmez_veya_toplanmaz": True,
    "bitisik_adaylar_display_disindadir": True,
    "izleme_listesi_bulgu_degildir": True,
    "gorunum_kiyasi_bilgi_oncelidir": True,
    "katalog_disi_kodlar_tahmin_edilmez": True,
}


def _fdi_str(bulgu: dict) -> str | None:
    try:
        n = int(bulgu.get("fdi"))
    except (TypeError, ValueError):
        return None
    return str(n) if 11 <= n <= 48 and divmod(n, 10)[0] in {1, 2, 3, 4} else None


def _dis_for(bulgu: dict, disler: list[dict]) -> dict | None:
    fdi = bulgu.get("fdi")
    if fdi is None:
        return None
    for dis in disler:
        try:
            if int(dis.get("fdi")) == int(fdi):
                return dis
        except (TypeError, ValueError):
            continue
    return None


def entegre_paket(panorama_sonuc: dict, *, zayif_adaylar: list[dict] | None = None) -> dict:
    """Pipeline sonucundan entegrasyon paketi kurar. Giriş dict'ini değiştirmez."""
    if not isinstance(panorama_sonuc, dict):
        raise ValueError("Panorama sonucu dict olmalıdır")
    ham_bulgular = [b for b in (panorama_sonuc.get("findings") or []) if isinstance(b, dict)]
    disler = [d for d in (panorama_sonuc.get("teeth") or []) if isinstance(d, dict)]
    yardimci = [h for h in (panorama_sonuc.get("helpers") or []) if isinstance(h, dict)]

    bilinen: list[dict] = []
    bilinmeyen: list[dict] = []
    for b in ham_bulgular:
        kod = str(b.get("finding_code") or "").upper()
        (bilinen if kod in FINDING_CATALOG else bilinmeyen).append(copy.deepcopy(b))

    bitisik = bitisik_bulgu_analizi(
        bulgular=copy.deepcopy(bilinen),
        disler=copy.deepcopy(disler),
        zayif_adaylar=copy.deepcopy(zayif_adaylar) if zayif_adaylar else None,
        yardimci_sinyaller=copy.deepcopy(yardimci),
    )

    bulgu_entegrasyonu = []
    for b in bilinen:
        kod = str(b.get("finding_code")).upper()
        dis = _dis_for(b, disler)
        kaynak_fdi = _fdi_str(b)
        kurallar = next(
            (r for r in bitisik["eslesme_raporu"] if r["kaynak_bulgu"] == kod and r.get("kaynak_fdi") == kaynak_fdi),
            None,
        )
        bulgu_entegrasyonu.append({
            "finding_code": kod,
            "label": b.get("label") or FINDING_CATALOG[kod][0],
            "category": FINDING_CATALOG[kod][1],
            "fdi": b.get("fdi"),
            "motor": b.get("motor"),
            "confidence": b.get("confidence"),
            "bbox": b.get("bbox"),
            "gorunum_kiyasi": gorunum_kiyasi({"finding_code": kod, "bbox": b.get("bbox")}, dis),
            "bitisik_kural_sayisi": kurallar["kural_sayisi"] if kurallar else 0,
        })

    # FDI diş bazlı birleşik görünüm: yayınlanmış bulgular + kanıtlı bitişik adaylar.
    dis_bazli: dict[str, dict] = {}
    for kayit in bulgu_entegrasyonu:
        fdi = kayit.get("fdi")
        if fdi is None:
            continue
        anahtar = str(int(fdi))
        hucre = dis_bazli.setdefault(anahtar, {"fdi": int(fdi), "bulgular": [], "bitisik_adaylar": []})
        hucre["bulgular"].append({"finding_code": kayit["finding_code"], "label": kayit["label"]})
    for aday in bitisik["bitisik_adaylari"]:
        fdi = aday.get("hedef_fdi")
        if fdi is None:
            continue
        anahtar = str(int(fdi))
        hucre = dis_bazli.setdefault(anahtar, {"fdi": int(fdi), "bulgular": [], "bitisik_adaylar": []})
        hucre["bitisik_adaylar"].append({
            "finding_code": aday["hedef_bulgu"],
            "label": aday["hedef_label"],
            "kaynak_bulgu": aday["kaynak_bulgu"],
            "kanit_turleri": sorted({k.get("tur") for k in aday["kanit"]}),
        })
    dis_bazli_liste = [dis_bazli[k] for k in sorted(dis_bazli, key=lambda s: int(s))]

    kategori_sayac = defaultdict(int)
    for kayit in bulgu_entegrasyonu:
        kategori_sayac[kayit["category"]] += 1

    ozet = [
        f"{len(bilinen)} bulgu entegre edildi; {len(bilinmeyen)} katalog dışı kayıt denetime ayrıldı.",
        f"Görünüm kıyası {len(bulgu_entegrasyonu)} bulgu için yapıldı (bilgi önceli).",
        f"{len(bitisik['bitisik_adaylari'])} kanıtlı bitişik aday, {len(bitisik['izleme_listesi'])} izleme listesi kaydı üretildi.",
        "Bitişik adaylar ve izleme listesi bulgu değildir; display akışına dahil edilmez.",
    ]

    return {
        "motor": ENTEGRE_MOTOR,
        "kaynak_engine": panorama_sonuc.get("engine"),
        "modality": panorama_sonuc.get("modality"),
        "bulgu_sayisi": len(bilinen),
        "kategori_dagilimi": dict(sorted(kategori_sayac.items())),
        "bulgu_entegrasyonu": bulgu_entegrasyonu,
        "bitisik_adaylari": bitisik["bitisik_adaylari"],
        "izleme_listesi": bitisik["izleme_listesi"],
        "eslesme_raporu": bitisik["eslesme_raporu"],
        "dis_bazli_ozet": dis_bazli_liste,
        "bilinmeyen_kayitlar": bilinmeyen,
        "ozet_tr": ozet,
        "politika": POLITIKA,
    }


def entegrasyon_ekle(panorama_sonuc: dict) -> dict:
    """Pipeline sonucuna `entegrasyon` paketini ekler; entegrasyon hata verirse
    temel sonuç aynen döner (vision servisi için fail-open kabuk)."""
    try:
        paket = entegre_paket(panorama_sonuc)
    except Exception as exc:  # entegrasyon hatası analiz sonucunu asla bozmaz
        return {
            **panorama_sonuc,
            "entegrasyon": {
                "motor": ENTEGRE_MOTOR,
                "hata": {"error_type": type(exc).__name__, "message": str(exc)},
            },
            "entegrasyon_uyari": "Entegrasyon paketi oluşturulamadı; temel sonuç değişmeden döndü.",
        }
    return {**panorama_sonuc, "entegrasyon": paket}


def panorama_entegre_analiz(image_path: str, *, patient_age: int | None = None) -> dict:
    """`pipeline.analyze_panorama` + entegrasyon paketi. Pipeline importu
    kasıtlı olarak lazy'dir: motor modülleri ağır bağımlılık olmadan test
    edilebilir ve diğer servislerden çağrılabilir."""
    from vision_service.pipeline import analyze_panorama

    sonuc = analyze_panorama(image_path, patient_age=patient_age)
    return {**sonuc, "entegrasyon": entegre_paket(sonuc)}
