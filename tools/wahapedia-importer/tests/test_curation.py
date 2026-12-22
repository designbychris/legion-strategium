import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import curation

class CurationTests(unittest.TestCase):
    def test_sentence_tooltip_with_short_source_label_proposes_label_but_keeps_source(self):
        data = {"catalogue_version": "0.2.0", "records": [{
            "equipment_id": "eq-machinator", "canonical_name": "A Model with a machinator array can use the Battlesmith (X) Special Rule twice in the same Turn.",
            "kind": "equipment", "review_flags": ["sentence_like_or_long_identity_name"],
            "source_appearances": [{"source_text": "Machinator Array", "source_type": "datasheet_wargear", "datasheet": "Forge Lord"}],
            "source_tooltip_evidence": [{"source_id": "tooltip_content1", "description": "Machinator Array rule text"}]
        }]}
        record = curation.curate_catalogue(data)["records"][0]
        self.assertEqual("review_equipment_name_from_source_appearance", record["proposed_disposition"])
        self.assertEqual("Machinator Array", record["proposed_name"])
        self.assertEqual("A Model with a machinator array can use the Battlesmith (X) Special Rule twice in the same Turn.", record["canonical_name"])
        self.assertEqual("Machinator Array", record["source_appearances"][0]["source_text"])

    def test_sentence_tooltip_without_safe_label_stays_manual_review(self):
        data = {"records": [{"equipment_id": "eq-rule", "canonical_name": "This Wargear item improves the Controlling Player’s Reserves Tests.",
                             "kind": "equipment", "source_appearances": [{"source_text": "This Wargear item improves the Controlling Player’s Reserves Tests."}]}]}
        record = curation.curate_catalogue(data)["records"][0]
        self.assertEqual("review_rule_or_effect_not_equipment", record["proposed_disposition"])
        self.assertEqual("", record["proposed_name"])

    def test_empty_none_name_is_not_promoted(self):
        record = curation.curate_catalogue({"records": [{"equipment_id": "eq-none", "canonical_name": "None", "kind": "equipment", "source_appearances": []}]})["records"][0]
        self.assertEqual("unresolved_missing_equipment_name", record["proposed_disposition"])

    def test_ordinary_equipment_is_retained_provisionally(self):
        record = curation.curate_catalogue({"records": [{"equipment_id": "eq-bolt", "canonical_name": "Bolt pistol", "kind": "equipment", "source_appearances": [{"source_text": "Bolt pistol"}]}]})["records"][0]
        self.assertEqual("retain_provisional_equipment_identity", record["proposed_disposition"])
        self.assertEqual("Bolt pistol", record["proposed_name"])


    def test_sentence_like_identity_without_equipment_label_remains_rule_review(self):
        record = curation.curate_catalogue({"records": [{
            "equipment_id": "eq-effect", "canonical_name": "Coriolis pattern power shields reduce the Damage of wounds suffered.",
            "kind": "equipment", "source_appearances": [{"source_text": "Coriolis pattern power shields reduce the Damage of wounds suffered."}]
        }]})["records"][0]
        self.assertEqual("review_rule_or_effect_not_equipment", record["proposed_disposition"])
        self.assertEqual("", record["proposed_name"])

    def test_missing_tooltip_anchor_is_explicitly_queued(self):
        record = curation.curate_catalogue({"records": [{
            "equipment_id": "eq-strato", "canonical_name": "Strato-vox", "kind": "equipment",
            "review_flags": ["no_tooltip_identity_anchor"],
            "source_appearances": [{"source_text": "Strato-vox", "source_type": "datasheet_wargear"}]
        }]})["records"][0]
        self.assertEqual("review_missing_tooltip_anchor", record["proposed_disposition"])

if __name__ == "__main__": unittest.main()
