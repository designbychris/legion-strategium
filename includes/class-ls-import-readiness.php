<?php
if (!defined('ABSPATH')) { exit; }
/** Read-only inspection of the live Strategium schema and release-scoped records. */
final class LS_Import_Readiness {
    private const CATALOGUE_TABLES = array('factions', 'units', 'detachments', 'rules', 'wargear');
    private const ALL_TABLES = array('editions', 'releases', 'factions', 'units', 'detachments', 'rules', 'wargear', 'armies', 'battles');

    public static function boot(): void {
        add_action('admin_menu', array(__CLASS__, 'admin_menu'));
    }

    public static function admin_menu(): void {
        add_submenu_page(
            'legion-strategium',
            __('Import Readiness', 'legion-strategium'),
            __('Import Readiness', 'legion-strategium'),
            'manage_options',
            'legion-strategium-import-readiness',
            array(__CLASS__, 'render')
        );
    }

    /** Return expected table presence and row counts without modifying the database. */
    private static function table_exists(string $name): bool {
        global $wpdb;
        $table = LS_Schema::table($name);
        $like = method_exists($wpdb, 'esc_like') ? $wpdb->esc_like($table) : addcslashes($table, '_%\\');
        $found = $wpdb->get_var($wpdb->prepare('SHOW TABLES LIKE %s', $like));
        return is_string($found) && $found === $table;
    }

    public static function database_snapshot(): array {
        global $wpdb;
        $tables = array();
        foreach (self::ALL_TABLES as $name) {
            $table = LS_Schema::table($name);
            $exists = self::table_exists($name);
            $tables[$name] = array(
                'name' => $table,
                'exists' => $exists,
                'rows' => $exists ? (int)$wpdb->get_var('SELECT COUNT(*) FROM ' . $table) : null,
            );
        }
        return array(
            'schema_version' => (string)get_option('ls_schema_version', '0'),
            'expected_schema_version' => LS_Schema::VERSION,
            'tables' => $tables,
            'releases' => ($tables['editions']['exists'] && $tables['releases']['exists']) ? self::release_snapshot() : array(),
        );
    }

    /** Return edition/release inventory and dependent record counts. */
    public static function release_snapshot(): array {
        global $wpdb;
        if (!self::table_exists('editions') || !self::table_exists('releases')) { return array(); }
        $sql = 'SELECT r.id, r.edition_id, r.version, r.status, r.published_at, e.slug AS edition_slug, e.title AS edition_title, e.status AS edition_status '
            . 'FROM ' . LS_Schema::table('releases') . ' r INNER JOIN ' . LS_Schema::table('editions') . ' e ON e.id = r.edition_id '
            . 'ORDER BY e.id ASC, r.id ASC';
        $rows = (array)$wpdb->get_results($sql);
        $out = array();
        foreach ($rows as $row) {
            $id = (int)$row->id;
            $counts = array();
            foreach (self::CATALOGUE_TABLES as $table) {
                $counts[$table] = (int)$wpdb->get_var($wpdb->prepare(
                    'SELECT COUNT(*) FROM ' . LS_Schema::table($table) . ' WHERE release_id = %d', $id
                ));
            }
            $counts['armies'] = (int)$wpdb->get_var($wpdb->prepare(
                'SELECT COUNT(*) FROM ' . LS_Schema::table('armies') . ' WHERE release_id = %d', $id
            ));
            $counts['battles'] = (int)$wpdb->get_var($wpdb->prepare(
                'SELECT COUNT(*) FROM ' . LS_Schema::table('battles') . ' b INNER JOIN ' . LS_Schema::table('armies') . ' a ON a.id = b.army_id WHERE a.release_id = %d', $id
            ));
            $classification = self::classify_release((string)$row->status, $counts);
            $out[] = array(
                'id' => $id,
                'classification' => $classification['key'],
                'classification_label' => $classification['label'],
                'classification_reason' => $classification['reason'],
                'cleanup_candidate' => $classification['cleanup_candidate'],
                'edition_id' => (int)$row->edition_id,
                'edition_slug' => (string)$row->edition_slug,
                'edition_title' => (string)$row->edition_title,
                'edition_status' => (string)$row->edition_status,
                'version' => (string)$row->version,
                'status' => (string)$row->status,
                'published_at' => $row->published_at,
                'counts' => $counts,
                'protected' => (string)$row->status === 'published' || $counts['armies'] > 0 || $counts['battles'] > 0,
            );
        }
        return $out;
    }


    /**
     * Classify a release conservatively. This is an advisory label only:
     * it never authorises deletion or modification of release data.
     */
    public static function classify_release(string $status, array $counts): array {
        $army_count = isset($counts['armies']) ? max(0, (int)$counts['armies']) : 0;
        $battle_count = isset($counts['battles']) ? max(0, (int)$counts['battles']) : 0;
        $status = strtolower(trim($status));

        if ($status === 'published') {
            return array(
                'key' => 'historical_published',
                'label' => __('Historical — published', 'legion-strategium'),
                'reason' => __('Published releases are preserved as historical ruleset records.', 'legion-strategium'),
                'cleanup_candidate' => false,
            );
        }
        if ($army_count > 0 || $battle_count > 0) {
            return array(
                'key' => 'referenced_history',
                'label' => __('Historical — referenced', 'legion-strategium'),
                'reason' => __('One or more saved armies or battles depend on this release.', 'legion-strategium'),
                'cleanup_candidate' => false,
            );
        }
        if ($status === 'draft') {
            return array(
                'key' => 'unreferenced_draft',
                'label' => __('Unreferenced draft — review only', 'legion-strategium'),
                'reason' => __('This draft has no recorded army or battle dependencies; inspect its contents before deciding whether it is test data.', 'legion-strategium'),
                'cleanup_candidate' => false,
            );
        }
        if ($status === 'retired') {
            return array(
                'key' => 'unreferenced_retired',
                'label' => __('Unreferenced retired — review only', 'legion-strategium'),
                'reason' => __('This retired release has no recorded army or battle dependencies; inspect its contents before deciding whether it is obsolete.', 'legion-strategium'),
                'cleanup_candidate' => false,
            );
        }
        return array(
            'key' => 'manual_review',
            'label' => __('Manual review required', 'legion-strategium'),
            'reason' => __('The release status or dependency evidence is insufficient for automatic classification.', 'legion-strategium'),
            'cleanup_candidate' => false,
        );
    }

    public static function render(): void {
        if (!current_user_can('manage_options')) { wp_die(esc_html__('Access denied.', 'legion-strategium')); }
        $snapshot = self::database_snapshot();
        echo '<div class="wrap"><h1>Import Readiness</h1>';
        echo '<p>This is a read-only inventory of the current Strategium database. It does not delete, migrate, clone or modify records.</p>';
        echo '<p><strong>Schema version:</strong> ' . esc_html($snapshot['schema_version']) . ' / expected ' . esc_html($snapshot['expected_schema_version']) . '</p>';
        echo '<h2>Database tables</h2><table class="widefat striped"><thead><tr><th>Table</th><th>Present</th><th>Rows</th></tr></thead><tbody>';
        foreach ($snapshot['tables'] as $name => $table) {
            echo '<tr><td>' . esc_html($table['name']) . '</td><td>' . ($table['exists'] ? 'Yes' : 'Missing') . '</td><td>' . ($table['exists'] ? (int)$table['rows'] : '—') . '</td></tr>';
        }
        echo '</tbody></table><h2>Edition and release inventory</h2>';
        if (!$snapshot['releases']) { echo '<p>No release records were found.</p>'; }
        foreach ($snapshot['releases'] as $release) {
            echo '<h3>' . esc_html($release['edition_title'] . ' — ' . $release['version']) . '</h3>';
            echo '<p>Edition: ' . esc_html($release['edition_status']) . ' · Release: ' . esc_html($release['status']) . ' · Release ID: ' . (int)$release['id'] . '</p>';
            echo '<p><strong>Classification:</strong> ' . esc_html($release['classification_label']) . '<br><span>' . esc_html($release['classification_reason']) . '</span></p>';
            echo '<table class="widefat striped"><thead><tr><th>Record type</th><th>Count</th></tr></thead><tbody>';
            foreach ($release['counts'] as $type => $count) { echo '<tr><td>' . esc_html(ucfirst($type)) . '</td><td>' . (int)$count . '</td></tr>'; }
            echo '</tbody></table>';
            if ($release['protected']) { echo '<p><strong>Preservation:</strong> Protected — published or referenced by army/battle records.</p>'; }
        }
        echo '<h2>Classification limitations</h2><ul><li>Release status and army/battle dependencies can identify protected historical releases.</li><li>Record counts alone cannot prove that individual records are test data or duplicates.</li><li>Unreferenced drafts and retired releases are review candidates only, never automatic cleanup candidates.</li><li>Individual record-level duplicate and test-data classification requires a separate content/provenance audit.</li></ul>';
        echo '<h2>Import safety notes</h2><ul><li>Published releases are treated as historical and must not be overwritten.</li><li>Army and battle records remain attached to their original release.</li><li>New imported content should be staged into a fresh draft release.</li><li>No cleanup or deletion is performed by this report.</li></ul></div>';
    }
}
