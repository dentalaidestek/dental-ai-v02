import unittest

from vision_service.motors.catalog import FINDING_CATALOG
from vision_service.motors.gorunum_kutuphanesi import (
    BOLGE_BEKLENTISI,
    GORUNUMLER,
    VALID_BOLGE,
    VALID_BOYUT,
    GorunumSekli,
    gorunum_kiyasi,
    gozlenen_bolge,
)

DIS_36 = {"fdi": 36, "bbox": [100, 200, 160, 400]}  # mandibula molar: kök alt 3'te 2


def _aday(kod: str, bbox, fdi=36):
    return {"finding_code": kod, "bbox": bbox, "fdi": fdi}


class GorunumKutuphanesiTests(unittest.TestCase):
    def test_kutuphane_48_bulguyu_kapsar(self):
        self.assertEqual(set(GORUNUMLER), set(FINDING_CATALOG))
        self.assertEqual(set(BOLGE_BEKLENTISI), set(FINDING_CATALOG))

    def test_her_bulgunun_gorunum_sekli_var(self):
        for kod, varyantlar in GORUNUMLER.items():
            self.assertGreaterEqual(len(varyantlar), 1, kod)
            for v in varyantlar:
                self.assertIsInstance(v, GorunumSekli)
                self.assertIn(v.bolge, VALID_BOLGE)
                self.assertIn(v.boyut_sinif, VALID_BOYUT)
                for alan in (v.ad, v.dansite, v.yerlesim, v.kontur, v.tipik_boyut, v.ayirt_edici_tr):
                    self.assertTrue(alan and alan.strip(), kod)

    def test_toplam_gorunum_sekli_sayisi_yuksek(self):
        toplam = sum(len(v) for v in GORUNUMLER.values())
        self.assertGreaterEqual(toplam, 100)

    def test_kron_bulgusu_kron_bolgesinde_eslesir(self):
        # FILLING mandibula dişinde kron bölgesine (üst %42) küçük aday
        sonuc = gorunum_kiyasi(_aday("FILLING", [110, 210, 130, 250]), DIS_36)
        self.assertEqual(sonuc["degerlendirilen_ozellikler"]["bolge"], "KRON")
        self.assertEqual(sonuc["uyum_skoru"], 1.0)
        self.assertEqual(sonuc["eksik_ozellikler"], [])

    def test_kanal_dolgusu_kok_bolgesinde_eslesir(self):
        # ROOT_CANAL_TREATED kök bölgesine (alt %68 içinde) dar aday
        sonuc = gorunum_kiyasi(_aday("ROOT_CANAL_TREATED", [120, 300, 130, 360]), DIS_36)
        self.assertEqual(sonuc["degerlendirilen_ozellikler"]["bolge"], "KOK")
        self.assertEqual(sonuc["uyum_skoru"], 1.0)

    def test_apikal_bulgu_apikal_bolgesinde_eslesir(self):
        # Mandibula 36: apical bölge ≈ [91, 373, 169, 388] (tooth_root_bbox + margin)
        sonuc = gorunum_kiyasi(_aday("PERIAPICAL_RADIOLUCENCY", [110, 375, 150, 400]), DIS_36)
        self.assertEqual(sonuc["degerlendirilen_ozellikler"]["bolge"], "APIKAL")
        self.assertEqual(sonuc["uyum_skoru"], 1.0)

    def test_yanlis_bolge_skoru_dusurur(self):
        # FILLING apikal bölgede: bölge beklentisi KRON; skor düşmeli
        sonuc = gorunum_kiyasi(_aday("FILLING", [110, 375, 150, 400]), DIS_36)
        self.assertEqual(sonuc["degerlendirilen_ozellikler"]["bolge"], "APIKAL")
        self.assertLess(sonuc["uyum_skoru"], 1.0)

    def test_dis_yoksa_ozellik_tahmin_edilmez(self):
        sonuc = gorunum_kiyasi(_aday("FILLING", [10, 10, 30, 30]), None)
        self.assertIsNone(sonuc["degerlendirilen_ozellikler"]["bolge"])
        self.assertIsNone(sonuc["degerlendirilen_ozellikler"]["boyut"])
        self.assertIn("bolge", sonuc["eksik_ozellikler"])
        self.assertIn("boyut", sonuc["eksik_ozellikler"])
        self.assertIn("bilgi önceli", sonuc["not"].lower())

    def test_katalog_disi_kod_fail_closed(self):
        with self.assertRaises(ValueError):
            gorunum_kiyasi({"finding_code": "OLMAYAN_KOD", "bbox": [0, 0, 1, 1]})

    def test_gozlenen_bolge_dis_disi(self):
        # Diş kutusunun dışında ama bir dişe atanmış kayıt
        bolge = gozlenen_bolge(_aday("JAW_RADIOLUCENT_LESION", [500, 500, 620, 700]), DIS_36)
        self.assertEqual(bolge, "DIS_DISI")

    def test_anatomi_bulgusu_kod_disindadir(self):
        # Diş bağlamı var ama kayıt hiçbir dişe atanmamış (fdi'siz) → ANATOMI
        dis_fdisiz = {"fdi": None, "bbox": [0, 0, 10, 10]}
        sonuc = gorunum_kiyasi({"finding_code": "CONDYLAR_FLATTENING", "bbox": [500, 500, 600, 700]}, dis_fdisiz)
        self.assertEqual(sonuc["degerlendirilen_ozellikler"]["bolge"], "ANATOMI")
        self.assertEqual(BOLGE_BEKLENTISI["CONDYLAR_FLATTENING"], frozenset({"ANATOMI"}))

    def test_kiyas_deterministik(self):
        a = gorunum_kiyasi(_aday("CROWN", [110, 210, 150, 260]), DIS_36)
        b = gorunum_kiyasi(_aday("CROWN", [110, 210, 150, 260]), DIS_36)
        self.assertEqual(a, b)
        self.assertEqual(a["en_uygun_gorunum"], "Metal altı kron")


if __name__ == "__main__":
    unittest.main()
