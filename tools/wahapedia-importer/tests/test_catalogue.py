import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import catalogue

class CatalogueTests(unittest.TestCase):
    def test_builds_review_record_with_source_appearance_and_tooltip_evidence(self):
        data = {
            "source": {"datasheets_sha256": "abc"},
            "tooltips": [{"source_id": "tooltip_content1", "name": "Bolt pistol", "description": "A sidearm."}],
            "equipment_lists": [{"name": "Legion Pistols", "source_id": "tooltip_content9", "entries": [
                {"name": "Bolt pistol", "source_text": "Bolt pistol +5 points", "cost": {"source_text": "+5 points"}, "tooltip_references": ["tooltip_content1"]}
            ]}],
            "datasheets": [],
            "equipment_identities": [{"equipment_id": "eq-bolt-pistol", "canonical_name": "Bolt pistol", "kind": "equipment", "aliases": ["Bolt pistol"], "source_tooltip_ids": ["tooltip_content1"], "datasheets": ["Praetor"], "source_types": ["datasheet_wargear"], "appearances": [{"source_type": "datasheet_wargear", "datasheet": "Praetor", "source_text": "Bolt pistol"}]}]
        }
        result = catalogue.build_catalogue(data)
        record = result["records"][0]
        self.assertEqual("eq-bolt-pistol", record["equipment_id"])
        self.assertEqual("review_ready", record["review_status"])
        self.assertEqual("Legion Pistols", record["equipment_list_contexts"][0]["list_name"])
        self.assertEqual("tooltip_content1", record["source_tooltip_evidence"][0]["source_id"])

    def test_sentence_like_identity_is_flagged_not_removed(self):
        data = {"tooltips": [], "equipment_lists": [], "datasheets": [], "equipment_identities": [
            {"equipment_id": "eq-rule", "canonical_name": "A Model can use this rule twice.", "kind": "equipment", "aliases": ["A Model can use this rule twice."], "source_tooltip_ids": [], "datasheets": [], "source_types": [], "appearances": []}
        ]}
        record = catalogue.build_catalogue(data)["records"][0]
        self.assertEqual("needs_review", record["review_status"])
        self.assertIn("sentence_like_or_long_identity_name", record["review_flags"])
        self.assertEqual("A Model can use this rule twice.", record["canonical_name"])

    def test_weapon_profiles_are_attached_by_exact_kind_and_name(self):
        data = {"tooltips": [], "equipment_lists": [], "datasheets": [
            {"name": "Praetor", "weapon_profiles": [{"kind": "ranged", "items": [{"name": "Bolt pistol", "profile_name": "", "profile": {"r": "12"}}]}]}
        ], "equipment_identities": [
            {"equipment_id": "eq-bolt", "canonical_name": "Bolt pistol", "kind": "ranged", "aliases": ["Bolt pistol"], "source_tooltip_ids": [], "datasheets": ["Praetor"], "source_types": ["weapon_profile"], "appearances": []}
        ]}
        record = catalogue.build_catalogue(data)["records"][0]
        self.assertEqual("12", record["weapon_profiles"][0]["profile"]["r"])

if __name__ == "__main__": unittest.main()
