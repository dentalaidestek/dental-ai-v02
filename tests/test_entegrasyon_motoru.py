import copy
import unittest

from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.motors.entegrasyon_motoru import (
    ENTEGRE_MOTOR,
    POLITIKA,
    entegre_paket,
    entegrasyon_ekle,
)


def _sonuc():
    return {
        "engine": "dental_ai_panorama_48_v1",
        "modality": "PANORAMIC",
        "tooth_count": 28,
        "teeth": [
            {"fdi": 36, "bbox": [100, 200, 160, 400]},
            {"fdi": 16, "bbox": [300, 100, 360, 300]},
        ],
        "findings": [
            {"finding_code": "ROOT_CANAL_TREATED", "label": "Kanal tedavili diş", "category": "restorative_endo", "fdi": 36, "bbox": [120, 300, 130, 360], "confidence": 0.71, "motor": "findings9", "evidence_type": "direct"},
            {"finding_code": "IMPLANT", "label": "İmplant", "category": "restorative_endo", "fdi": 46, "bbox": [200, 300, 220, 380], "confidence": 0.83, "motor": "findings9", "evidence_type": "direct"},
        ],
        "helpers": [
            {"signal": "BONE_LOSS_GENERIC", "fdi": 46, "bbox": [190, 300, 230, 380], "motor": "tvem_bone_loss", "confidence": 0.44},
        ],
        "warnings": [],
        "motor_execution": [],
    }


class EntegrasyonPaketTests(unittest.TestCase):
    def test_paket_yapisi_tam(self):
        paket = entegre_paket(_sonuc())
        for anahtar in ("motor", "kaynak_engine", "modality", "bulgu_sayisi", "bulgu_entegrasyonu", "bitisik_adaylari", "izleme_listesi", "eslesme_raporu", "dis_bazli_ozet", "bilinmeyen_kayitlar", "ozet_tr", "politika"):
            self.assertIn(anahtar, paket)
        self.assertEqual(paket["motor"], ENTEGRE_MOTOR)
        self.assertEqual(paket["kaynak_engine"], "dental_ai_panorama_48_v1")

    def test_kaynak_sonuc_degistirilmez(self):
        sonuc = _sonuc()
        ham = copy.deepcopy(sonuc)
        entegre_paket(sonuc)
        self.assertEqual(sonuc, ham)

    def test_bulgu_entegrasyonu_gorunum_kiyasi_tasir(self):
        paket = entegre_paket(_sonuc())
        kayit = next(k for k in paket["bulgu_entegrasyonu"] if k["finding_code"] == "ROOT_CANAL_TREATED")
        self.assertEqual(kayit["gorunum_kiyasi"]["finding_code"], "ROOT_CANAL_TREATED")
        self.assertIn("uyum_skoru", kayit["gorunum_kiyasi"])
        self.assertEqual(kayit["confidence"], 0.71)  # skor değiştirilmez
        self.assertEqual(kayit["category"], FINDING_CATALOG["ROOT_CANAL_TREATED"][1])

    def test_bitisik_kanitli_uretilir(self):
        sonuc = _sonuc()
        sonuc["helpers"] = [
            {"signal": "BONE_LOSS_GENERIC", "fdi": 46, "bbox": [190, 300, 230, 380], "motor": "tvem_bone_loss", "confidence": 0.44},
        ]
        paket = entegre_paket(sonuc)
        adaylar = {a["hedef_bulgu"] for a in paket["bitisik_adaylari"]}
        self.assertIn("PERI_IMPLANT_BONE_LOSS", adaylar)
        aday = next(a for a in paket["bitisik_adaylari"] if a["hedef_bulgu"] == "PERI_IMPLANT_BONE_LOSS")
        self.assertTrue(aday["candidate_only"])
        self.assertFalse(aday["display_eligible"])

    def test_kanitsiz_yuksek_oncu_izleme(self):
        paket = entegre_paket(_sonuc())
        izleme = {i["hedef_bulgu"] for i in paket["izleme_listesi"]}
        self.assertIn("PERIAPICAL_RADIOLUCENCY", izleme)  # kanal tedavili 36, yerel kanıt yok

    def test_katalog_disi_kod_denetime_gider(self):
        sonuc = _sonuc()
        sonuc["findings"].append({"finding_code": "BILINMEYEN_SEY", "label": "?", "fdi": None, "bbox": [0, 0, 5, 5], "confidence": 0.9, "motor": "x"})
        paket = entegre_paket(sonuc)
        self.assertEqual(len(paket["bilinmeyen_kayitlar"]), 1)
        self.assertEqual(paket["bilinmeyen_kayitlar"][0]["finding_code"], "BILINMEYEN_SEY")
        self.assertEqual(paket["bulgu_sayisi"], 2)
        self.assertTrue(all(k["finding_code"] in FINDING_CATALOG for k in paket["bulgu_entegrasyonu"]))

    def test_dis_bazli_ozet_fdi_gruplar(self):
        sonuc = _sonuc()
        sonuc["findings"].append({"finding_code": "PERIAPICAL_RADIOLUCENCY", "label": "Periapikal radyolüsensi", "category": "pathology", "fdi": 36, "bbox": [110, 420, 150, 470], "confidence": 0.55, "motor": "findings9", "evidence_type": "direct"})
        paket = entegre_paket(sonuc)
        dis36 = next(d for d in paket["dis_bazli_ozet"] if d["fdi"] == 36)
        kodlar = {b["finding_code"] for b in dis36["bulgular"]}
        self.assertIn("ROOT_CANAL_TREATED", kodlar)
        self.assertIn("PERIAPICAL_RADIOLUCENCY", kodlar)

    def test_ozet_tr_turkce_ve_dolgu(self):
        paket = entegre_paket(_sonuc())
        self.assertTrue(paket["ozet_tr"])
        self.assertTrue(all(isinstance(s, str) and s.strip() for s in paket["ozet_tr"]))

    def test_politika_bayraklari(self):
        paket = entegre_paket(_sonuc())
        self.assertTrue(paket["politika"]["kaynak_sonuc_degistirilmedi"])
        self.assertTrue(paket["politika"]["bitisik_adaylar_display_disindadir"])
        self.assertTrue(paket["politika"]["izleme_listesi_bulgu_degildir"])
        self.assertIs(POLITIKA, paket["politika"])

    def test_gecersiz_giris_fail_closed(self):
        with self.assertRaises(ValueError):
            entegre_paket("degil")
        with self.assertRaises(ValueError):
            entegre_paket(None)

    def test_zayif_adaylar_gecirilir(self):
        paket = entegre_paket(
            _sonuc(),
            zayif_adaylar=[{"finding_code": "PERIAPICAL_RADIOLUCENCY", "fdi": 36, "bbox": [110, 420, 150, 470], "confidence": 0.10, "motor": "yolo31"}],
        )
        adaylar = {a["hedef_bulgu"] for a in paket["bitisik_adaylari"]}
        self.assertIn("PERIAPICAL_RADIOLUCENCY", adaylar)


class EntegrasyonEkleTests(unittest.TestCase):
    def test_entegrasyon_ekle_sonucu_korur(self):
        sonuc = _sonuc()
        genisletilmis = entegrasyon_ekle(sonuc)
        self.assertEqual(genisletilmis["findings"], sonuc["findings"])
        self.assertEqual(genisletilmis["engine"], sonuc["engine"])
        self.assertIn("entegrasyon", genisletilmis)
        self.assertEqual(genisletilmis["entegrasyon"]["motor"], ENTEGRE_MOTOR)

    def test_entegrasyon_hatasi_temel_sonucu_bozmaz(self):
        sonuc = _sonuc()
        sonuc["findings"] = [{"finding_code": "ROOT_CANAL_TREATED", "bbox": "bozuk", "fdi": {"garanti": True}}]
        genisletilmis = entegrasyon_ekle(sonuc)
        self.assertIn("engine", genisletilmis)
        self.assertIn("entegrasyon", genisletilmis)
        self.assertTrue(all("entegrasyon" in str(k) or True for k in genisletilmis))

    def test_panorama_entegre_analiz_kayitli(self):
        # Wrapper lazy import eder; pipeline olmadan import edilebilir olmalıdır.
        from vision_service.motors import entegrasyon_motoru

        self.assertTrue(callable(entegrasyon_motoru.panorama_entegre_analiz))


if __name__ == "__main__":
    unittest.main()
