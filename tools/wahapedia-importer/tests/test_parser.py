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

    def test_model_scope_matches_only_explicit_profile_names(self):
        html = """<div class="datasheet"><div class="dsH2Header">Mounted Praetor</div>
        <div class="dsHeader">WARGEAR</div><div><ul><li>Twin bolter (Outrider Praetor only)</li><li>Bolt pistol</li></ul></div>
        <div class="dsHeader">OPTIONS</div><div class="Columns2 dsProfile"><ul><li>This Praetor on Scimitar Jetbike may exchange its heavy bolter.</li></ul></div>
        <table class="wTable dsProfile"><tr><td></td><td>LD</td><td>CL</td><td>WP</td><td>IN</td></tr>
        <tr><td></td><td>M</td><td>WS</td><td>BS</td><td>S</td><td>T</td><td>W</td><td>I</td><td>A</td><td>LD</td><td>CL</td><td>WP</td><td>IN</td><td>SAV</td><td>INV</td></tr>
        <tr><td>Outrider Praetor (⌀75 x 25mm)</td><td>10</td><td>9</td><td>9</td><td>8</td></tr><tr><td>Outrider Praetor (⌀75 x 25mm)</td><td>14</td><td>6</td><td>5</td><td>4</td><td>4</td><td>5</td><td>5</td><td>5</td><td>10</td><td>9</td><td>9</td><td>8</td><td>2+</td><td>4+</td></tr>
        <tr><td>Praetor on Scimitar Jetbike (⌀60mm)</td><td>10</td><td>9</td><td>9</td><td>9</td></tr><tr><td>Praetor on Scimitar Jetbike (⌀60mm)</td><td>16</td><td>6</td><td>5</td><td>4</td><td>4</td><td>5</td><td>5</td><td>5</td><td>10</td><td>9</td><td>9</td><td>9</td><td>2+</td><td>4+</td></tr></table></div>"""
        soup = BeautifulSoup(html, "html.parser")
        result = parse.parse_datasheet(soup.select_one("div.datasheet"), 1)
        self.assertEqual("model_specific", result["wargear_entries"][0]["model_scope"])
        self.assertEqual(["Outrider Praetor"], result["wargear_entries"][0]["matched_model_profiles"])
        self.assertEqual("not_explicitly_model_scoped", result["wargear_entries"][1]["model_scope"])
        option = result["option_blocks"][0]["entries"][0]
        self.assertEqual(["Praetor on Scimitar Jetbike"], option["matched_model_profiles"])

    def test_model_scope_prefers_longest_profile_label(self):
        entries = [{"text": "The Veteran Sergeant may exchange its bolt pistol."}]
        profiles = [{"name": "Veteran Sergeant (⌀32mm)"}, {"name": "Veteran (⌀32mm)"}]
        mapped = parse.annotate_model_scope(entries, profiles)
        self.assertEqual(["Veteran Sergeant"], mapped[0]["matched_model_profiles"])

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


if __name__ == '__main__':
    unittest.main()
