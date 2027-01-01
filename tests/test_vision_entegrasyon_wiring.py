import unittest
from unittest import mock

from app import vision_llm_context as vlc


def _raw_modal_payload():
    return {
        "fdi": [
            {"fdi": 36, "bbox": [100, 200, 160, 400]},
            {"fdi": 37, "bbox": [160, 210, 220, 400]},
        ],
        "findings9": [
            {"label": "Dental Filling", "confidence": 0.82, "bbox": [110, 210, 140, 250]},
            {"label": "Root Canal Filling", "confidence": 0.71, "bbox": [120, 300, 130, 360]},
        ],
        "oralguard4": [],
    }


def _raw_with_weak_caries():
    # 37 komşusunda zayıf CARIES adayı: bitişik motorun zayif_aday kanıtı
    payload = _raw_modal_payload()
    payload["findings9"].append({"label": "Decay", "confidence": 0.10, "bbox": [170, 220, 200, 260]})
    return payload


class ModalPanoramaEntegrasyonTests(unittest.TestCase):
    def _run(self, payload):
        with mock.patch.object(vlc, "_modal_infer", return_value=payload):
            return vlc._modal_panorama_result("/tmp/ornek.jpg")

    def test_entegrasyon_paketi_eklenir(self):
        sonuc = self._run(_raw_modal_payload())
        self.assertIn("entegrasyon", sonuc)
        paket = sonuc["entegrasyon"]
        self.assertEqual(paket["motor"], "entegrasyon_motoru_v1")
        self.assertEqual(paket["bulgu_sayisi"], 2)
        for anahtar in ("bulgu_entegrasyonu", "bitisik_adaylari", "izleme_listesi", "ozet_tr", "politika"):
            self.assertIn(anahtar, paket)

    def test_bulgulara_fdi_atanir(self):
        sonuc = self._run(_raw_modal_payload())
        kodlar = {b["finding_code"]: b.get("fdi") for b in sonuc["findings"]}
        self.assertEqual(kodlar["FILLING"], "36")
        self.assertEqual(kodlar["ROOT_CANAL_TREATED"], "36")

    def test_zayif_aday_bitisik_kanit_olur(self):
        # 36'daki dolgu + komşu 37'deki zayıf CARIES → FILLING→CARIES FDI_KOMSU kuralı
        sonuc = self._run(_raw_with_weak_caries())
        adaylar = {a["hedef_bulgu"]: a for a in sonuc["entegrasyon"]["bitisik_adaylari"]}
        self.assertIn("CARIES", adaylar)
        aday = adaylar["CARIES"]
        self.assertEqual(aday["hedef_fdi"], "37")
        self.assertTrue(all(k["tur"] == "zayif_aday" for k in aday["kanit"]))
        self.assertTrue(aday["candidate_only"])
        self.assertFalse(aday["display_eligible"])

    def test_kanitsiz_yuksek_oncu_izleme_listesinde(self):
        sonuc = self._run(_raw_modal_payload())
        izleme = {i["hedef_bulgu"] for i in sonuc["entegrasyon"]["izleme_listesi"]}
        self.assertIn("PERIAPICAL_RADIOLUCENCY", izleme)

    def test_display_bulgu_listesi_degismez(self):
        sonuc = self._run(_raw_modal_payload())
        kodlar = sorted(b["finding_code"] for b in sonuc["findings"])
        self.assertEqual(kodlar, ["FILLING", "ROOT_CANAL_TREATED"])
        self.assertTrue(all(b.get("display_eligible") for b in sonuc["findings"]))
        # bitişik adaylar bulgu listesine sızmadı
        self.assertNotIn("CARIES", kodlar)

    def test_entegrasyon_hatasi_yolu_bozmaz(self):
        with mock.patch.object(vlc, "_modal_infer", return_value=_raw_modal_payload()), \
                mock.patch.dict("sys.modules", {"vision_service.motors.entegrasyon_motoru": None}):
            sonuc = vlc._modal_panorama_result("/tmp/ornek.jpg")
        self.assertTrue(sonuc.get("ok"))
        self.assertEqual(len(sonuc["findings"]), 2)


class SlimResultTests(unittest.TestCase):
    def test_slim_entegrasyon_paketini_tasir(self):
        with mock.patch.object(vlc, "_modal_infer", return_value=_raw_with_weak_caries()):
            sonuc = vlc._modal_panorama_result("/tmp/ornek.jpg")
        slim = vlc._slim_result(sonuc, source_image_id="panoramic:1:örnek.jpg")
        self.assertIsInstance(slim["entegrasyon"], dict)
        self.assertEqual(slim["entegrasyon"]["motor"], "entegrasyon_motoru_v1")
        self.assertEqual(len(slim["findings"]), 2)

    def test_slim_entegrasyonsuz_kayitta_none_tasir(self):
        slim = vlc._slim_result({"findings": [], "teeth": []})
        self.assertIsNone(slim["entegrasyon"])

    def test_slim_yapisal_alanlar_korunur(self):
        with mock.patch.object(vlc, "_modal_infer", return_value=_raw_modal_payload()):
            sonuc = vlc._modal_panorama_result("/tmp/ornek.jpg")
        slim = vlc._slim_result(sonuc)
        self.assertEqual(slim["engine"], "dental_ai_panorama_modal_v1")
        self.assertEqual(slim["modality"], "PANORAMIC")
        self.assertEqual(len(slim["teeth"]), 2)


if __name__ == "__main__":
    unittest.main()
