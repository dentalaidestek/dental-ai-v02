import unittest

from vision_service.motors.bitisik_motoru import (
    BITISIK_ONCU_TABLOSU,
    VALID_KAPSAM,
    VALID_ONCU,
    YARDIMCI_SINYAL_DESTEK,
    bitisik_bulgu_analizi,
    bos_eslesme_istatistigi,
    gozlenen_eslesme,
    komsu_fdi,
    vaka_eslesme_ekle,
)
from vision_service.motors.catalog import FINDING_CATALOG


def _bulgu(kod: str, fdi=None, bbox=None, confidence=0.8, motor="findings9"):
    return {"finding_code": kod, "fdi": fdi, "bbox": bbox or [10, 10, 40, 40], "confidence": confidence, "motor": motor, "label": FINDING_CATALOG[kod][0], "category": FINDING_CATALOG[kod][1], "evidence_type": "direct"}


class BitisikTabloTests(unittest.TestCase):
    def test_tablo_48_kaynak_bulguyu_kapsar(self):
        kaynaklar = {r.kaynak for r in BITISIK_ONCU_TABLOSU}
        self.assertEqual(kaynaklar, set(FINDING_CATALOG))

    def test_tum_kurallar_katalog_icinde_ve_kendi_disinda(self):
        for r in BITISIK_ONCU_TABLOSU:
            self.assertIn(r.kaynak, FINDING_CATALOG)
            self.assertIn(r.hedef, FINDING_CATALOG)
            self.assertNotEqual(r.kaynak, r.hedef)
            self.assertIn(r.kapsam, VALID_KAPSAM)
            self.assertIn(r.oncu, VALID_ONCU)
            self.assertTrue(r.iliski_tr)

    def test_yuksek_oncu_ciftleri_karsilikli_dosya_uyumlu(self):
        # Birlikte-görülme bilgi önceliği çift yönlü tanımlanmalıdır.
        yuksek = {(r.kaynak, r.hedef) for r in BITISIK_ONCU_TABLOSU if r.oncu == "YUKSEK"}
        ters = {(h, k) for (k, h) in yuksek if (h, k) in {(a, b) for a, b in yuksek}}
        self.assertGreater(len(ters), 20)

    def test_komsu_fdi_mantigi(self):
        self.assertEqual(komsu_fdi(11), [12])
        self.assertEqual(komsu_fdi(12), [11, 13])
        self.assertEqual(komsu_fdi(48), [47])
        self.assertEqual(komsu_fdi(15), [14, 16])
        self.assertEqual(komsu_fdi(21), [22])
        self.assertEqual(komsu_fdi(55), [])
        self.assertEqual(komsu_fdi(None), [])

    def test_yardimci_sinyal_hedefleri_katalogda(self):
        for sinyal, hedefler in YARDIMCI_SINYAL_DESTEK.items():
            self.assertTrue(sinyal)
            for h in hedefler:
                self.assertIn(h, FINDING_CATALOG)


class BitisikAnalizTests(unittest.TestCase):
    def test_kanit_zayif_adayla_aday_uretir(self):
        # ROOT_CANAL_TREATED (36) + aynı dişte zayıf PERIAPICAL_RADIOLUCENCY adayı
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("ROOT_CANAL_TREATED", 36)],
            zayif_adaylar=[{"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": 36, "bbox": [10, 10, 30, 30], "confidence": 0.10, "motor": "yolo31"}],
        )
        adaylar = sonuc["bitisik_adaylari"]
        self.assertEqual(len(adaylar), 1)
        aday = adaylar[0]
        self.assertEqual(aday["hedef_bulgu"], "PERIAPICAL_RADIOLUCENCY")
        self.assertEqual(aday["hedef_fdi"], "36")
        self.assertTrue(aday["candidate_only"])
        self.assertFalse(aday["display_eligible"])
        self.assertEqual(aday["validation_status"], "CANDIDATE_NOT_VALIDATED")
        self.assertEqual(aday["kanit"][0]["tur"], "zayif_aday")

    def test_kanit_yardimci_sinyalle_aday_uretir(self):
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("IMPLANT", 46)],
            yardimci_sinyaller=[{"signal": "BONE_LOSS_GENERIC", "fdi": 46, "bbox": [10, 10, 30, 30], "motor": "tvem_bone_loss"}],
        )
        adaylar = [a for a in sonuc["bitisik_adaylari"] if a["hedef_bulgu"] == "PERI_IMPLANT_BONE_LOSS"]
        self.assertEqual(len(adaylar), 1)
        self.assertEqual(adaylar[0]["kanit"][0]["tur"], "yardimci_sinyal")

    def test_kanitsiz_yuksek_oncu_izleme_listesine_gider(self):
        sonuc = bitisik_bulgu_analizi(bulgular=[_bulgu("ROOT_CANAL_TREATED", 36)])
        aday_hedefler = {a["hedef_bulgu"] for a in sonuc["bitisik_adaylari"]}
        izleme_hedefler = {i["hedef_bulgu"] for i in sonuc["izleme_listesi"]}
        self.assertNotIn("PERIAPICAL_RADIOLUCENCY", aday_hedefler)
        self.assertIn("PERIAPICAL_RADIOLUCENCY", izleme_hedefler)
        kayit = next(i for i in sonuc["izleme_listesi"] if i["hedef_bulgu"] == "PERIAPICAL_RADIOLUCENCY")
        self.assertEqual(kayit["oncu"], "YUKSEK")
        self.assertIn("bulgu değildir", kayit["aciklama"])

    def test_ayni_dis_kapsami_ayni_fdi_bakar(self):
        # RECURRENT_CARIES kuralı FDI_AYNI'dır: aday aynı dişte kabul edilir.
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("FILLING", 36)],
            zayif_adaylar=[{"finding_code": "RECURRENT_CARIES", "fdi": 36, "bbox": [10, 10, 30, 30], "confidence": 0.09, "motor": "insmile12"}],
        )
        adaylar = [a for a in sonuc["bitisik_adaylari"] if a["hedef_bulgu"] == "RECURRENT_CARIES"]
        self.assertEqual(len(adaylar), 1)
        self.assertEqual(adaylar[0]["hedef_fdi"], "36")

    def test_komsu_dis_kapsami_komsu_fdi_bakar(self):
        # FILLING → CARIES kuralı FDI_KOMSU'dur: komşu 37'deki zayıf aday kabul edilir.
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("FILLING", 36)],
            zayif_adaylar=[{"finding_code": "CARIES", "fdi": 37, "bbox": [10, 10, 30, 30], "confidence": 0.09, "motor": "insmile12"}],
        )
        adaylar = [a for a in sonuc["bitisik_adaylari"] if a["hedef_bulgu"] == "CARIES"]
        self.assertEqual(len(adaylar), 1)
        self.assertEqual(adaylar[0]["hedef_fdi"], "37")

    def test_kapsam_disi_kanit_kabul_edilmez(self):
        # FILLING (36) → CARIES kuralı FDI_KOMSU: 47 komşu değil, kabul edilmez
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("FILLING", 36)],
            zayif_adaylar=[{"finding_code": "CARIES", "fdi": 47, "bbox": [10, 10, 30, 30], "confidence": 0.09, "motor": "insmile12"}],
        )
        adaylar = [a for a in sonuc["bitisik_adaylari"] if a["hedef_bulgu"] == "CARIES"]
        self.assertEqual(adaylar, [])

    def test_fdisiz_zayif_aday_tahmin_edilmez(self):
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("ROOT_CANAL_TREATED", 36)],
            zayif_adaylar=[{"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": None, "bbox": [10, 10, 30, 30], "confidence": 0.10, "motor": "tvem_periapical3"}],
        )
        adaylar = [a for a in sonuc["bitisik_adaylari"] if a["hedef_bulgu"] == "PERIAPICAL_RADIOLUCENCY"]
        self.assertEqual(adaylar, [])

    def test_giris_kayitlari_degistirilmez(self):
        kaynak = _bulgu("CROWN", 16)
        orijinal = dict(kaynak)
        bitisik_bulgu_analizi(bulgular=[kaynak])
        self.assertEqual(kaynak, orijinal)

    def test_eslesme_raporu_kaynak_basina_kurallar_verir(self):
        sonuc = bitisik_bulgu_analizi(bulgular=[_bulgu("CARIES", 26)])
        self.assertEqual(len(sonuc["eslesme_raporu"]), 1)
        rapor = sonuc["eslesme_raporu"][0]
        self.assertEqual(rapor["kaynak_bulgu"], "CARIES")
        self.assertEqual(rapor["kaynak_fdi"], "26")
        self.assertGreater(rapor["kural_sayisi"], 0)


class IstatistikTests(unittest.TestCase):
    def test_vaka_eslesme_gozlenen_oran_uretir(self):
        ist = bos_eslesme_istatistigi()
        # Vaka 1: 36'da kanal + 36'da apikal radyolüsent (FDI_AYNI eşleşme)
        vaka_eslesme_ekle(ist, [_bulgu("ROOT_CANAL_TREATED", 36), _bulgu("PERIAPICAL_RADIOLUCENCY", 36)])
        # Vaka 2: sadece kanal tedavili diş
        vaka_eslesme_ekle(ist, [_bulgu("ROOT_CANAL_TREATED", 36)])
        self.assertEqual(ist["vakalar"], 2)
        gozlenen = gozlenen_eslesme(ist, "ROOT_CANAL_TREATED", "PERIAPICAL_RADIOLUCENCY")
        self.assertEqual(gozlenen["vaka_sayisi"], 2)
        self.assertEqual(gozlenen["birlikte_gorulen"], 1)
        self.assertEqual(gozlenen["gozlenen_oran"], 0.5)

    def test_fdi_ayni_kapsami_farkli_disde_sayilmaz(self):
        ist = bos_eslesme_istatistigi()
        vaka_eslesme_ekle(ist, [_bulgu("ROOT_CANAL_TREATED", 36), _bulgu("PERIAPICAL_RADIOLUCENCY", 46)])
        gozlenen = gozlenen_eslesme(ist, "ROOT_CANAL_TREATED", "PERIAPICAL_RADIOLUCENCY")
        self.assertEqual(gozlenen["birlikte_gorulen"], 0)

    def test_analiz_istatistigi_baglar(self):
        ist = bos_eslesme_istatistigi()
        vaka_eslesme_ekle(ist, [_bulgu("ROOT_CANAL_TREATED", 36), _bulgu("PERIAPICAL_RADIOLUCENCY", 36)])
        sonuc = bitisik_bulgu_analizi(
            bulgular=[_bulgu("ROOT_CANAL_TREATED", 36)],
            zayif_adaylar=[{"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": 36, "bbox": [10, 10, 30, 30], "confidence": 0.10, "motor": "yolo31"}],
            eslesme_istatistigi=ist,
        )
        aday = sonuc["bitisik_adaylari"][0]
        self.assertEqual(aday["gozlenen_eslesme"]["gozlenen_oran"], 1.0)

    def test_gecersiz_havuz_reddedilir(self):
        with self.assertRaises(ValueError):
            vaka_eslesme_ekle({}, [_bulgu("CARIES", 26)])


if __name__ == "__main__":
    unittest.main()
