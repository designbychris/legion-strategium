import sys
import unittest
from pathlib import Path
from bs4 import BeautifulSoup
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parse

class ParserTests(unittest.TestCase):
    def test_profile_parser_combines_split_characteristic_rows(self):
        html = '''<table class="wTable dsProfile"><tr><td></td><td>LD</td><td>CL</td><td>WP</td><td>IN</td></tr>
        <tr><td></td><td>M</td><td>WS</td><td>BS</td><td>S</td><td>T</td><td>W</td><td>I</td><td>A</td><td>LD</td><td>CL</td><td>WP</td><td>IN</td><td>SAV</td><td>INV</td></tr>
        <tr><td>Praetor</td><td>8</td><td>8</td><td>8</td><td>8</td></tr>
        <tr><td>Praetor</td><td>7</td><td>6</td><td>5</td><td>4</td><td>4</td><td>4</td><td>5</td><td>4</td><td>8</td><td>8</td><td>8</td><td>8</td><td>2+</td><td>5+</td></tr></table>'''
        soup = BeautifulSoup(html, 'html.parser')
        profiles = parse.parse_profiles(soup.table)
        self.assertEqual(1, len(profiles))
        stats = profiles[0]['characteristics']
        self.assertEqual('7', stats['movement'])
        self.assertEqual('8', stats['leadership'])
        self.assertEqual('8', stats['intelligence'])
        self.assertEqual('2+', stats['save'])
        self.assertEqual('5+', stats['invulnerable_save'])

    def test_weapon_table_recognises_ranged_profile(self):
        html = '''<table class="wTable"><tr><td>Ranged Weapon</td></tr>
        <tr><td>Ranged Weapon</td><td>R</td><td>FP</td><td>RS</td><td>AP</td><td>D</td><td>Special Rules</td><td>Traits</td></tr>
        <tr><td>Banestrike Bolter</td><td>24</td><td>2</td><td>5</td><td>4</td><td>1</td><td>Breaching (6+)</td><td>Assault</td></tr></table>'''
        soup = BeautifulSoup(html, 'html.parser')
        weapon = parse.parse_weapon_table(soup.table)
        self.assertEqual('ranged', weapon['kind'])
        self.assertEqual('24', weapon['items'][0]['profile']['r'])
        self.assertEqual('Breaching (6+)', weapon['items'][0]['profile']['special_rules'])

    def test_tooltip_content_span_extracts_title_body_and_links(self):
        html = '''<div class="tooltip_templates"><span id="tooltip_content00001"><div class="tooltip_header">Deep Strike</div><p>Units may enter play.</p><a href="/rules/#Deep-Strike">Deep Strike rules</a></span></div>'''
        records, warnings = parse.parse_tooltips(html)
        self.assertEqual([], warnings)
        self.assertEqual(1, len(records))
        self.assertEqual('tooltip_content00001', records[0]['source_id'])
        self.assertEqual('Deep Strike', records[0]['name'])
        self.assertIn('Units may enter play.', records[0]['description'])
        self.assertEqual('/rules/#Deep-Strike', records[0]['links'][0]['href'])


    def test_vehicle_profile_table_is_parsed_without_inventing_infantry_stats(self):
        html = """<table class="wTable dsProfile"><tr><td>Armour</td><td>Transport Capacity</td></tr>
        <tr><td>M</td><td>BS</td><td>Front</td><td>Side</td><td>Rear</td><td>HP</td></tr>
        <tr><td>Rhino (⌀Use model)</td></tr>
        <tr><td>Rhino (⌀Use model)</td><td>12</td><td>4</td><td>12</td><td>11</td><td>10</td><td>5</td></tr></table>"""
        soup = BeautifulSoup(html, 'html.parser')
        profiles = parse.parse_profiles(soup.table)
        self.assertEqual(1, len(profiles))
        self.assertEqual('vehicle', profiles[0]['profile_type'])
        self.assertEqual('12', profiles[0]['characteristics']['movement'])
        self.assertEqual('12', profiles[0]['characteristics']['front_armour'])
        self.assertEqual('5', profiles[0]['characteristics']['hull_points'])
        self.assertNotIn('weapon_skill', profiles[0]['characteristics'])

    def test_datasheet_preserves_wargear_and_option_list_entries_with_tooltip_refs(self):
        html = """<div class="datasheet">
        <div class="dsH2Header">Test Praetor</div>
        <div class="dsHeader">WARGEAR:</div>
        <div class="dsAbility"><ul class="dsList"><li><span data-tooltip-content="#tooltip_content00011">Bolt pistol</span></li><li>Frag grenades</li></ul></div>
        <div class="dsHeader">OPTIONS:</div>
        <div class="Columns2 dsProfile"><div><ul><li>Exchange its bolt pistol for a plasma pistol.</li><li><span data-tooltip-content="#tooltip_content00012">Melta bombs</span> +5 Points.</li></ul></div></div>
        </div>"""
        soup = BeautifulSoup(html, "html.parser")
        result = parse.parse_datasheet(soup.select_one("div.datasheet"), 1)
        self.assertEqual(["Bolt pistol", "Frag grenades"],
                         [x["text"] for x in result["wargear_entries"]])
        self.assertEqual(["tooltip_content00011"],
                         result["wargear_entries"][0]["tooltip_references"])
        self.assertEqual(2, len(result["option_blocks"][0]["entries"]))
        self.assertEqual(["tooltip_content00012"],
                         result["option_blocks"][0]["entries"][1]["tooltip_references"])

    def test_slug_is_stable_and_unicode_safe(self):
        self.assertEqual('the-lions-sword', parse.slugify('The Lion’s Sword'))


    def test_weapon_table_preserves_parent_weapon_and_firing_modes(self):
        html = """<table class="wTable">
        <tr><td>Ranged Weapon</td></tr>
        <tr><td>Ranged Weapon</td><td>R</td><td>FP</td><td>RS</td><td>AP</td><td>D</td><td>Special Rules</td><td>Traits</td></tr>
        <tr><td>The Medusan Carapace</td></tr>
        <tr><td>The Medusan Carapace</td></tr>
        <tr><td>- Alpha-12</td></tr>
        <tr><td>- Alpha-12</td><td>18</td><td>2</td><td>7</td><td>4</td><td>1</td><td>Breaching (4+)</td><td>Plasma</td></tr>
        <tr><td>- Epsilon-415</td></tr>
        <tr><td>- Epsilon-415</td><td>18</td><td>2</td><td>6</td><td>3</td><td>1</td><td>Shock (Pinned)</td><td>Graviton</td></tr>
        </table>"""
        soup = BeautifulSoup(html, "html.parser")
        weapon = parse.parse_weapon_table(soup.table)
        self.assertEqual(2, len(weapon["items"]))
        self.assertEqual("The Medusan Carapace", weapon["items"][0]["name"])
        self.assertEqual("Alpha-12", weapon["items"][0]["profile_name"])
        self.assertEqual("Epsilon-415", weapon["items"][1]["profile_name"])
        self.assertEqual("7", weapon["items"][0]["profile"]["rs"])


    def test_option_normalisation_groups_choices_and_preserves_costs(self):
        entries = [
            {"source_index": 1, "text": "This Model may have its weapon exchanged for one of the following:", "tooltip_references": []},
            {"source_index": 2, "text": "Volkite charger +10 Points", "tooltip_references": []},
            {"source_index": 3, "text": "Plasma cannon Free", "tooltip_references": []},
            {"source_index": 4, "text": "This Model may have melta bombs selected for it for +5 Points.", "tooltip_references": []},
        ]
        result = parse.normalise_option_entries(entries)
        self.assertEqual("instruction", result[0]["normalised"]["entry_role"])
        self.assertEqual("alternative", result[1]["normalised"]["entry_role"])
        self.assertEqual(result[1]["normalised"]["choice_group"], result[2]["normalised"]["choice_group"])
        self.assertEqual(10, result[1]["normalised"]["cost"]["value"])
        self.assertEqual(0, result[2]["normalised"]["cost"]["value"])
        self.assertEqual("instruction", result[3]["normalised"]["entry_role"])
        self.assertTrue(result[3]["normalised"]["source_text_preserved"])


    def test_equipment_list_extracts_entries_costs_tooltips_and_footnotes(self):
        html = """<span id="tooltip_content00964"><div class="tooltip_header">Legion Heavy Weapons</div>
        <ul class="dsDash Pts"><li><span>- <span data-tooltip-content="#tooltip_content00148">Heavy bolter</span></span><div>+10 points</div></li>
        <li><span>- <span data-tooltip-content="#tooltip_content00156">Shrapnel cannon</span><sup>1</sup></span><div>+15 points</div></li></ul>
        <br/><sup>1</sup> This item can be selected for a Model with the Iron Warriors Trait.</span>"""
        soup = BeautifulSoup(html, "html.parser")
        result = parse.parse_equipment_list(soup.span)
        self.assertEqual("Legion Heavy Weapons", result["name"])
        self.assertEqual(2, len(result["entries"]))
        self.assertEqual("Heavy bolter", result["entries"][0]["name"])
        self.assertEqual(10, result["entries"][0]["cost"]["value"])
        self.assertEqual(["tooltip_content00148"], result["entries"][0]["tooltip_references"])
        self.assertEqual(["1"], result["entries"][1]["footnote_markers"])
        self.assertIn("Iron Warriors Trait", result["footnotes"][0]["text"])

    def test_tooltip_parser_attaches_structured_equipment_list(self):
        html = """<span id="tooltip_content00001"><div class="tooltip_header">Legion Pistols</div>
        <ul class="dsDash Pts"><li><span>- <span data-tooltip-content="#tooltip_content00002">Bolt pistol</span></span><div>Free</div></li></ul></span>"""
        records, warnings = parse.parse_tooltips(html)
        self.assertEqual([], warnings)
        self.assertEqual(1, len(records))
        self.assertEqual("Legion Pistols", records[0]["equipment_list"]["name"])
        self.assertEqual(0, records[0]["equipment_list"]["entries"][0]["cost"]["value"])


    def test_parse_files_resolves_datasheet_equipment_list_by_exact_tooltip_id(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            datasheets = root / "datasheets.html"
            tooltips = root / "tooltips.html"
            datasheets.write_text("""<div class="datasheet"><div class="dsH2Header">Test Squad</div>
            <div class="dsHeader">WARGEAR:</div><div><ul><li><span data-tooltip-content="#tooltip_content00001">Legion Pistols</span></li></ul></div>
            </div>""", encoding="utf-8")
            tooltips.write_text("""<span id="tooltip_content00001"><div class="tooltip_header">Legion Pistols</div>
            <ul class="dsDash Pts"><li><span>- <span data-tooltip-content="#tooltip_content00002">Bolt pistol</span></span><div>Free</div></li></ul></span>""", encoding="utf-8")
            result = parse.parse_files(datasheets, tooltips)
        self.assertEqual(1, len(result["equipment_lists"]))
        self.assertEqual("tooltip_content00001", result["datasheets"][0]["equipment_list_references"][0]["source_id"])
        self.assertEqual(1, result["summary"]["resolved_equipment_list_references"])

    def test_equipment_identity_groups_exact_names_across_source_contexts(self):
        datasheets = [{
            "name": "Test Squad",
            "wargear_entries": [{"text": "Heavy bolter", "tooltip_references": ["tooltip_content00002"]}],
            "option_blocks": [{"entries": [{"text": "May take a heavy bolter", "tooltip_references": ["tooltip_content00002"]}]}],
            "weapon_profiles": [{"kind": "ranged", "items": [{"name": "Heavy bolter", "profile_name": "", "profile": {"r": "36"}, "source_row_name": "Heavy bolter"}]}],
        }]
        tooltips = [{"source_id": "tooltip_content00002", "name": "Heavy bolter"}]
        result = parse.build_equipment_identities(datasheets, tooltips)
        self.assertEqual(1, len(result["identities"]))
        identity = result["identities"][0]
        self.assertEqual("Heavy bolter", identity["canonical_name"])
        self.assertEqual(3, identity["appearance_count"])
        self.assertEqual({"datasheet_wargear", "datasheet_option", "weapon_profile"}, set(identity["source_types"]))
        self.assertTrue(identity["equipment_id"].startswith("eq-heavy-bolter-"))

    def test_equipment_identity_keeps_different_weapon_kinds_separate(self):
        result = parse.build_equipment_identities([], [])
        self.assertEqual([], result["identities"])
        datasheets = [{"name": "Test", "wargear_entries": [], "option_blocks": [],
                       "weapon_profiles": [{"kind": "ranged", "items": [{"name": "Combat blade", "profile_name": "", "profile": {}, "source_row_name": "Combat blade"}]},
                                           {"kind": "melee", "items": [{"name": "Combat blade", "profile_name": "", "profile": {}, "source_row_name": "Combat blade"}]}]}]
        result = parse.build_equipment_identities(datasheets, [])
        self.assertEqual(2, len(result["identities"]))
        self.assertEqual({"ranged", "melee"}, {x["kind"] for x in result["identities"]})


if __name__ == '__main__':
    unittest.main()
