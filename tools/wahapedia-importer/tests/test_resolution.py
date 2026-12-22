import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import resolution


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.queue = {"curation_version": "0.1.0", "records": [{
            "equipment_id": "eq-rule", "canonical_name": "A Model with a widget gains a rule.",
            "proposed_name": "Widget", "source_name_candidates": [{"name": "Widget"}],
            "source_tooltip_evidence": [{"description": "Widget A useful item. Rules text."}],
            "source_appearances": [{"source_text": "Widget"}],
        }, {
            "equipment_id": "eq-held", "canonical_name": "Strato-vox",
            "proposed_name": "Strato-vox", "source_name_candidates": [],
            "source_tooltip_evidence": [], "source_appearances": [{"source_text": "Strato-vox"}],
        }]}

    def test_accepts_source_supported_name_without_overwriting_original_identity(self):
        manifest = {"manifest_version": "1", "records": [{
            "equipment_id": "eq-rule", "decision": resolution.ACCEPT,
            "resolved_name": "Widget", "reason": "Exact source label and tooltip title.",
        }]}
        result = resolution.apply_resolutions(self.queue, manifest)
        record = result["records"][0]
        self.assertEqual("A Model with a widget gains a rule.", record["canonical_name"])
        self.assertEqual("Widget", record["resolved_name"])
        self.assertEqual("accepted_source_supported_name", record["resolution_status"])

    def test_hold_does_not_invent_a_name(self):
        manifest = {"records": [{"equipment_id": "eq-held", "decision": "hold_missing_tooltip_anchor",
                                 "resolved_name": "", "reason": "Missing anchor."}]}
        record = resolution.apply_resolutions(self.queue, manifest)["records"][1]
        self.assertEqual("", record["resolved_name"])
        self.assertEqual("Strato-vox", record["canonical_name"])
        self.assertEqual("held_missing_tooltip_anchor", record["resolution_status"])

    def test_rejects_name_not_present_in_source_candidates(self):
        manifest = {"records": [{"equipment_id": "eq-rule", "decision": resolution.ACCEPT,
                                 "resolved_name": "Invented Widget"}]}
        with self.assertRaises(resolution.ResolutionError):
            resolution.apply_resolutions(self.queue, manifest)

    def test_rejects_accepted_name_without_matching_tooltip_heading(self):
        self.queue["records"][0]["source_tooltip_evidence"][0]["description"] = "Something else."
        manifest = {"records": [{"equipment_id": "eq-rule", "decision": resolution.ACCEPT,
                                 "resolved_name": "Widget"}]}
        with self.assertRaises(resolution.ResolutionError):
            resolution.apply_resolutions(self.queue, manifest)

    def test_rejects_duplicate_manifest_decisions(self):
        entry = {"equipment_id": "eq-held", "decision": "hold_missing_tooltip_anchor", "resolved_name": ""}
        with self.assertRaises(resolution.ResolutionError):
            resolution.apply_resolutions(self.queue, {"records": [entry, entry]})

    def test_unlisted_records_remain_unchanged(self):
        result = resolution.apply_resolutions(self.queue, {"records": []})
        self.assertEqual("unchanged_outside_manifest", result["records"][0]["resolution_status"])
        self.assertEqual("A Model with a widget gains a rule.", result["records"][0]["resolved_name"])


if __name__ == "__main__":
    unittest.main()
