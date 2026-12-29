import unittest

from training.source_catalog import (
    SOURCES,
    automatic_sources,
    commercial_training_sources,
    license_lane_is_valid,
    research_test_sources,
)
from training.vision48_specialists import NAMES31, NAMES_Z
from vision_service.motors.catalog import FINDING_CATALOG


class TrainingSourceTests(unittest.TestCase):
    def test_automatic_training_sources_exist(self):
        # Transport layer: unattended-downloadable sources. Fixed allowlist of the
        # two original specialist tracks plus the verified 80x80 continuation
        # inputs — new entries require an explicit decision, not silent growth.
        keys = {s.key for s in automatic_sources()}
        self.assertEqual(keys, {
            "kaggle31", "zenodo14",
            "children_pano_80x80", "periapical_extra_80x80", "dental_xray_seg64_80x80",
            "oral_cancer_photo_80x80", "mouth_oral_diseases_80x80", "oral_lesion_malignancy_80x80",
        })

    def test_commercial_pool_excludes_nc_and_unknown_licenses(self):
        # License-classified pools: every automatic source has a valid lane and
        # NC/unknown sources can never enter the commercial training pool.
        automatic = automatic_sources()
        for s in automatic:
            self.assertTrue(license_lane_is_valid(s.license_lane), s.key)
        commercial = {s.key for s in commercial_training_sources()}
        research = {s.key for s in research_test_sources()}
        # Partition: every automatic source lands in exactly one pool.
        self.assertEqual(commercial | research, {s.key for s in automatic})
        self.assertFalse(commercial & research)
        # Observed non-commercial / unknown licenses must be excluded from commercial.
        self.assertNotIn("dental_xray_seg64_80x80", commercial)  # CC BY-NC-SA 4.0
        self.assertIn("dental_xray_seg64_80x80", research)
        self.assertNotIn("mouth_oral_diseases_80x80", commercial)  # license Unknown
        self.assertIn("mouth_oral_diseases_80x80", research)
        # Permissive lanes stay commercial-eligible.
        for key in ("kaggle31", "zenodo14", "children_pano_80x80",
                    "periapical_extra_80x80", "oral_cancer_photo_80x80",
                    "oral_lesion_malignancy_80x80"):
            self.assertIn(key, commercial)

    def test_specialist_tracks_do_not_retrain_existing_nine_as_outputs(self):
        pinned = {
            "MISSING_TOOTH", "IMPACTED_TOOTH", "FILLING", "CROWN", "BRIDGE",
            "IMPLANT", "ROOT_CANAL_TREATED", "CARIES", "PERIAPICAL_RADIOLUCENCY",
        }
        outputs = set(NAMES31.values()) | set(NAMES_Z.values())
        self.assertFalse(outputs & pinned)

    def test_canonical_specialist_outputs_are_known_findings_or_explicit_helpers(self):
        helpers = {
            "ROOT_RESORPTION_GENERIC", "PRIMARY_TOOTH_HELPER", "MANDIBULAR_CANAL_HELPER",
            "BONE_LOSS_GENERIC", "CYST_HELPER", "BONE_DEFECT_HELPER",
        }
        for name in set(NAMES31.values()) | set(NAMES_Z.values()):
            self.assertTrue(name in FINDING_CATALOG or name in helpers, name)

    def test_rvg_and_caries_sources_cover_hard_missing_labels(self):
        self.assertIn("UNERUPTED_TOOTH", SOURCES["roboflow_rvg18"].target_signals)
        self.assertIn("CALCULUS", SOURCES["roboflow_caries87"].target_signals)
        self.assertIn("UNDERFILLED_ROOT_CANAL", SOURCES["roboflow_caries87"].target_signals)
        self.assertIn("OVERFILLED_ROOT_CANAL", SOURCES["roboflow_caries87"].target_signals)

    def test_new_research_candidates_are_not_automatic_training_sources(self):
        research_keys = {
            "roboflow_apex_resorption",
            "roboflow_lamina_pdl",
            "roboflow_furcation_detection",
            "roboflow_tmj_morphology",
        }
        self.assertTrue(research_keys <= set(SOURCES))
        automatic = {s.key for s in automatic_sources()}
        self.assertFalse(research_keys & automatic)
        for key in research_keys:
            self.assertEqual(SOURCES[key].access, "hosted_model_or_export_required")

    def test_generic_resorption_candidate_does_not_invent_internal_external_subtypes(self):
        signals = set(SOURCES["roboflow_apex_resorption"].target_signals)
        self.assertIn("ROOT_RESORPTION_GENERIC", signals)
        self.assertNotIn("EXTERNAL_ROOT_RESORPTION", signals)
        self.assertNotIn("INTERNAL_ROOT_RESORPTION", signals)

    def test_tmj_research_source_remains_helper_only(self):
        signals = set(SOURCES["roboflow_tmj_morphology"].target_signals)
        self.assertEqual(signals, {"TMJ_MORPHOLOGY_HELPER"})
        self.assertNotIn("CONDYLAR_FLATTENING", signals)
        self.assertNotIn("CONDYLAR_EROSION", signals)

    def test_lamina_pdl_candidate_names_exact_targets_but_is_not_pass_evidence(self):
        signals = set(SOURCES["roboflow_lamina_pdl"].target_signals)
        self.assertIn("LOSS_OF_LAMINA_DURA", signals)
        self.assertIn("WIDENED_PDL", signals)
        self.assertIn("FURCATION_BONE_LOSS", signals)
        self.assertNotEqual(SOURCES["roboflow_lamina_pdl"].access, "automatic_http")
        self.assertNotEqual(SOURCES["roboflow_lamina_pdl"].access, "automatic_kagglehub")

    def test_new_verified_mendeley_sources_are_explicitly_allowlisted(self):
        # no_silent_growth: the two 2026-12-29 sources are registered deliberately.
        # They are SHA-256-verified, CC BY 4.0, holdout-intersection-zero datasets,
        # but they stay OUT of the automatic transport pool (promotion is a
        # separate explicit decision) and never change the 8-key automatic set.
        expected = {"implant_system_300", "apico_715"}
        self.assertTrue(expected <= set(SOURCES))
        automatic = {s.key for s in automatic_sources()}
        self.assertFalse(expected & automatic)
        for key in expected:
            self.assertEqual(SOURCES[key].access, "public_mendeley_verified")
            self.assertEqual(SOURCES[key].license_lane, "commercial_ok")

    def test_implant_source_does_not_claim_bone_loss_evidence(self):
        # Implant-system brand boxes are a NEW capability; they are NOT bone-level
        # geometry GT, so PERI_IMPLANT_BONE_LOSS must stay out of its signals.
        signals = set(SOURCES["implant_system_300"].target_signals)
        self.assertEqual(signals, {"IMPLANT"})
        self.assertNotIn("PERI_IMPLANT_BONE_LOSS", signals)

    def test_apico_source_maps_to_periapical_and_endo_targets_only(self):
        signals = set(SOURCES["apico_715"].target_signals)
        self.assertEqual(signals, {"PERIAPICAL_RADIOLUCENCY", "ENDO_POST"})

    def test_panoramic_apical_3926_has_pai_severity_evidence_and_commercial_lane(self):
        src = SOURCES["panoramic_apical_3926"]
        self.assertIn("PAI_SEVERITY_HELPER", src.target_signals)
        self.assertIn("PERIAPICAL_RADIOLUCENCY", src.target_signals)
        self.assertEqual(src.license_lane, "commercial_ok")  # CC BY 4.0 verified 2026-12-29
        self.assertIn("17,004/17,004", src.note)  # annotation verification proof stays pinned

    def test_tur4_roboflow_sources_registered_and_not_automatic(self):
        # no_silent_growth: the seven TUR-4 (2026-12-29) live-verified Roboflow sources
        # are registered deliberately. All stay OUT of the automatic transport pool
        # (promotion remains an explicit owner decision); the 8-key automatic set
        # is unchanged. All are CC BY 4.0 at the project page (live WebFetch check).
        expected = {
            "roboflow_resorption_pano60", "roboflow_resorption_pano60b",
            "roboflow_rvg_dadad2800", "roboflow_rgbteeth2500",
            "roboflow_oral_lesion195", "roboflow_intraoral_scanner5758",
            "roboflow_opg_cfi1300",
        }
        self.assertTrue(expected <= set(SOURCES))
        automatic = {s.key for s in automatic_sources()}
        self.assertFalse(expected & automatic)
        self.assertEqual(len(automatic), 8)  # automatic set unchanged by TUR-4
        for key in expected:
            self.assertEqual(SOURCES[key].access, "public_dataset_export_required")
            self.assertEqual(SOURCES[key].license_lane, "commercial_ok")

    def test_tur4_resorption_sources_carry_explicit_subtype_labels(self):
        # roboflow_resorption_pano60/pano60b are the FIRST sources whose raw labels
        # explicitly split 'External resorption' vs 'Internal resorption' (plus
        # dilaceration, root fracture, underfilled canal filling) — the subtype
        # signals are source-labelled GT, not inferred splits.
        for key in ("roboflow_resorption_pano60", "roboflow_resorption_pano60b"):
            signals = set(SOURCES[key].target_signals)
            self.assertIn("EXTERNAL_ROOT_RESORPTION", signals)
            self.assertIn("INTERNAL_ROOT_RESORPTION", signals)
            self.assertIn("ROOT_DILACERATION", signals)
            self.assertIn("ROOT_FRACTURE", signals)
            self.assertIn("UNDERFILLED_ROOT_CANAL", signals)
        # Generic-source discipline is unchanged: the dead apex project's audit
        # entry still must NOT claim subtype evidence it never labelled.
        apex = set(SOURCES["roboflow_apex_resorption"].target_signals)
        self.assertNotIn("EXTERNAL_ROOT_RESORPTION", apex)
        self.assertNotIn("INTERNAL_ROOT_RESORPTION", apex)

    def test_tur4_dadad_rvg_keeps_generic_resorption_discipline(self):
        # dadad-rvg labels resorption generically → generic signal only.
        signals = set(SOURCES["roboflow_rvg_dadad2800"].target_signals)
        self.assertIn("ROOT_RESORPTION_GENERIC", signals)
        self.assertNotIn("EXTERNAL_ROOT_RESORPTION", signals)
        self.assertNotIn("INTERNAL_ROOT_RESORPTION", signals)

    def test_tur4_photo_lane_sources_stay_out_of_xray_lanes(self):
        # RGB photo sources must not be presented as radiographic evidence.
        for key in ("roboflow_rgbteeth2500", "roboflow_oral_lesion195",
                    "roboflow_intraoral_scanner5758"):
            self.assertEqual(SOURCES[key].modality, "INTRAORAL_PHOTO")

    def test_tur4_rechecked_legacy_roboflow_pages_confirmed_live(self):
        # 2026-12-29 TUR-4 live re-check notes pinned on the three legacy entries.
        for key in ("roboflow_rvg18", "roboflow_caries87", "roboflow_lesi_intraoral"):
            self.assertIn("CONFIRMED LIVE", SOURCES[key].note)
            self.assertEqual(SOURCES[key].license_lane, "commercial_ok")


if __name__ == "__main__":
    unittest.main()
