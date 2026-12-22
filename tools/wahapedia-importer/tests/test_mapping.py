import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mapping


class MappingPreviewTests(unittest.TestCase):
    def setUp(self):
        self.source = {"source": {"sha256": "abc"}, "datasheets": [{
            "source_id": "ds-1", "slug": "test-unit", "name": "Test Unit",
            "faction_source_id": "fac-1", "points": 100, "model_profiles": [{"name": "Marine"}],
            "source_text": "Original wording",
        }]}
        self.resolved = {"records": [{
            "equipment_id": "eq-1", "canonical_name": "Boltgun", "resolved_name": "Boltgun",
            "resolution_status": "accepted_source_supported_name", "kind": "ranged",
            "weapon_profiles": [{"profile": {"range": "24"}}],
        }, {
            "equipment_id": "eq-2", "canonical_name": "Unknown Item",
            "resolution_status": "unchanged_outside_manifest", "kind": "equipment",
        }]}

    def test_maps_datasheet_to_unit_shape_but_leaves_foreign_keys_unassigned(self):
        result = mapping.build_mapping_preview(self.source, self.resolved)
        unit = next(r for r in result["records"] if r["target_table"] == "ls_units")
        self.assertEqual("Test Unit", unit["target_fields"]["title"])
        self.assertIsNone(unit["target_fields"]["release_id"])
        self.assertIn("faction_crosswalk_not_defined", unit["blockers"])
        self.assertEqual("ds-1", unit["target_fields"]["data"]["source"]["datasheet_id"])

    def test_only_manifest_accepted_equipment_is_review_ready(self):
        result = mapping.build_mapping_preview(self.source, self.resolved)
        gear = [r for r in result["records"] if r["target_table"] == "ls_wargear"]
        self.assertEqual("review_ready", gear[0]["review_status"])
        self.assertEqual("blocked", gear[1]["review_status"])

    def test_never_assigns_database_or_release_ids(self):
        result = mapping.build_mapping_preview(self.source, self.resolved)
        self.assertFalse(result["target_schema"]["database_ids_assigned"])
        self.assertTrue(all(r["target_fields"]["release_id"] is None for r in result["records"]))

    def test_reports_unmapped_catalogue_types(self):
        result = mapping.build_mapping_preview(self.source, self.resolved)
        self.assertEqual(0, result["summary"]["detachments_mapped"])
        self.assertIn("factions", result["unmapped"])
        self.assertIn("rules", result["unmapped"])

    def test_is_explicitly_read_only(self):
        result = mapping.build_mapping_preview(self.source, self.resolved)
        self.assertEqual("read_only_mapping_preview_not_import_payload", result["status"])
        self.assertTrue(any("No database writes" in item for item in result["safety"]))


if __name__ == "__main__":
    unittest.main()
