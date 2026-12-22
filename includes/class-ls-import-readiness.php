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

        if ($status === 'trashed') {
            return array(
                'key' => 'trashed',
                'label' => 'In Trash',
                'reason' => 'The release is retained for recovery and is not an active import target.',
                'cleanup_candidate' => false,
            );
        }
        if ($status === 'published') {
            return array(
                'key' => 'historical_published',
                'label' => 'Historical — published',
                'reason' => 'Published releases are preserved as historical ruleset records.',
                'cleanup_candidate' => false,
            );
        }
        if ($army_count > 0 || $battle_count > 0) {
            return array(
                'key' => 'referenced_history',
                'label' => 'Historical — referenced',
                'reason' => 'One or more saved armies or battles depend on this release.',
                'cleanup_candidate' => false,
            );
        }
        if ($status === 'draft') {
            return array(
                'key' => 'unreferenced_draft',
                'label' => 'Unreferenced draft — review only',
                'reason' => 'This draft has no recorded army or battle dependencies; inspect its contents before deciding whether it is test data.',
                'cleanup_candidate' => false,
            );
        }
        if ($status === 'retired') {
            return array(
                'key' => 'unreferenced_retired',
                'label' => 'Unreferenced retired — review only',
                'reason' => 'This retired release has no recorded army or battle dependencies; inspect its contents before deciding whether it is obsolete.',
                'cleanup_candidate' => false,
            );
        }
        return array(
            'key' => 'manual_review',
            'label' => 'Manual review required',
            'reason' => 'The release status or dependency evidence is insufficient for automatic classification.',
            'cleanup_candidate' => false,
        );
    }


    /**
     * Read-only record-level inventory. Cross-release slug matches are reported
     * as lineage/review signals, never treated as proof of duplicate data.
     */
    public static function record_audit_snapshot(): array {
        global $wpdb;
        $types = array('factions', 'units', 'detachments', 'rules', 'wargear');
        $releases = self::release_snapshot();
        $release_map = array();
        foreach ($releases as $release) { $release_map[(int)$release['id']] = $release; }

        $records = array();
        $identity_releases = array();
        foreach ($types as $type) {
            if (!self::table_exists($type)) { continue; }
            $sql = 'SELECT id, release_id, slug, title, data'
                . ($type === 'units' ? ', faction_id' : '')
                . ' FROM ' . LS_Schema::table($type) . ' ORDER BY release_id ASC, id ASC';
            $rows = (array)$wpdb->get_results($sql, ARRAY_A);
            foreach ($rows as $row) {
                $release_id = (int)$row['release_id'];
                $slug = strtolower(trim((string)$row['slug']));
                $identity = $type . '|' . $slug;
                if (!isset($identity_releases[$identity])) { $identity_releases[$identity] = array(); }
                $identity_releases[$identity][$release_id] = true;
                $records[] = array(
                    'type' => $type,
                    'id' => (int)$row['id'],
                    'release_id' => $release_id,
                    'slug' => (string)$row['slug'],
                    'title' => (string)$row['title'],
                    'data_present' => isset($row['data']) && trim((string)$row['data']) !== '',
                    'faction_id' => $type === 'units' ? (int)$row['faction_id'] : null,
                    'classification' => '',
                    'classification_reason' => '',
                    'cleanup_candidate' => false,
                    'cross_release_match' => false,
                );
            }
        }

        foreach ($records as &$record) {
            $release = $release_map[$record['release_id']] ?? null;
            $identity = $record['type'] . '|' . strtolower(trim($record['slug']));
            $cross_release = isset($identity_releases[$identity]) && count($identity_releases[$identity]) > 1;
            $record['cross_release_match'] = $cross_release;
            $classification = self::classify_record(
                $release ? (string)$release['status'] : '',
                $release ? (int)$release['counts']['armies'] : 0,
                $record['slug'],
                $record['title'],
                $record['data_present'],
                $cross_release
            );
            $record['classification'] = $classification['key'];
            $record['classification_reason'] = $classification['reason'];
            $record['cleanup_candidate'] = false;
        }
        unset($record);

        return array(
            'total' => count($records),
            'records' => $records,
            'summary' => array(
                'protected_historical' => count(array_filter($records, static fn($r) => $r['classification'] === 'protected_historical')),
                'incomplete_review' => count(array_filter($records, static fn($r) => $r['classification'] === 'incomplete_review')),
                'repeated_across_releases_review' => count(array_filter($records, static fn($r) => $r['classification'] === 'repeated_across_releases_review')),
                'catalogue_record' => count(array_filter($records, static fn($r) => $r['classification'] === 'catalogue_record')),
            ),
        );
    }

    /** Pure, conservative record classification; never authorises cleanup. */
    public static function classify_record(string $release_status, int $army_dependencies, string $slug, string $title, bool $data_present, bool $cross_release_match = false): array {
        $release_status = strtolower(trim($release_status));
        if ($release_status === 'published' || $army_dependencies > 0) {
            return array('key' => 'protected_historical', 'reason' => 'The containing release is published or has saved-army dependencies.');
        }
        if (trim($slug) === '' || trim($title) === '' || !$data_present) {
            return array('key' => 'incomplete_review', 'reason' => 'The record has a missing slug, title or data payload and needs manual inspection.');
        }
        if ($cross_release_match) {
            return array('key' => 'repeated_across_releases_review', 'reason' => 'The same record type and slug appears in more than one release; this may be legitimate release lineage.');
        }
        return array('key' => 'catalogue_record', 'reason' => 'The record has basic identifying fields and no detected cross-release slug match.');
    }


    /**
     * Group matching catalogue identities across releases for reuse review.
     * A slug match is a candidate relationship only; no record is copied or changed.
     */
    public static function build_reuse_groups(array $records): array {
        $groups = array();
        foreach ($records as $record) {
            $type = isset($record['type']) ? (string)$record['type'] : '';
            $slug = isset($record['slug']) ? strtolower(trim((string)$record['slug'])) : '';
            $release_id = isset($record['release_id']) ? (int)$record['release_id'] : 0;
            if ($type === '' || $slug === '' || $release_id < 1) { continue; }
            $key = $type . '|' . $slug;
            if (!isset($groups[$key])) {
                $groups[$key] = array('type'=>$type, 'slug'=>$slug, 'records'=>array(), 'release_ids'=>array());
            }
            $groups[$key]['records'][] = array(
                'id' => isset($record['id']) ? (int)$record['id'] : 0,
                'release_id' => $release_id,
                'title' => isset($record['title']) ? (string)$record['title'] : '',
                'classification' => isset($record['classification']) ? (string)$record['classification'] : '',
            );
            $groups[$key]['release_ids'][$release_id] = true;
        }
        $out = array();
        foreach ($groups as $group) {
            if (count($group['release_ids']) < 2) { continue; }
            $group['release_ids'] = array_map('intval', array_keys($group['release_ids']));
            sort($group['release_ids']);
            $group['record_count'] = count($group['records']);
            $group['review_status'] = 'lineage_review';
            $group['reason'] = 'Matching type and slug across releases may indicate legitimate cloned-release lineage; compare source data before reuse.';
            $group['reuse_candidate'] = false;
            $out[] = $group;
        }
        return $out;
    }

    /** Build a read-only cross-release reuse report from the record inventory. */
    public static function reuse_analysis_snapshot(): array {
        $audit = self::record_audit_snapshot();
        $groups = self::build_reuse_groups($audit['records']);
        return array(
            'total_groups' => count($groups),
            'groups' => $groups,
            'reuse_approved' => 0,
            'requires_review' => count($groups),
            'note' => 'No record is approved for reuse automatically. Matching slugs are review leads, not proof of equivalent content.',
        );
    }

    /** Pure target-state decision used by persistence and tests. */
    public static function target_state(int $target_id, string $release_status, bool $locked = false): array {
        if ($target_id < 1) {
            return array('valid' => false, 'locked' => false, 'target_id' => 0, 'reason' => 'No import target is selected.');
        }
        if (strtolower(trim($release_status)) !== 'draft') {
            return array('valid' => false, 'locked' => $locked, 'target_id' => 0, 'reason' => 'The selected release is no longer an editable draft.');
        }
        return array(
            'valid' => true,
            'locked' => $locked,
            'target_id' => $target_id,
            'reason' => $locked ? 'An import operation is in progress; the valid target is locked against changes.' : 'The selected release is an editable draft.',
        );
    }

    /** Resolve the stored target against the live release status on every read. */
    public static function active_target_snapshot(): array {
        $stored = get_option('ls_import_target', array());
        if (!is_array($stored)) { $stored = array(); }
        $target_id = isset($stored['release_id']) ? (int)$stored['release_id'] : 0;
        $locked = !empty($stored['locked']);
        if ($target_id < 1) {
            return self::target_state(0, '', $locked);
        }
        global $wpdb;
        $status = $wpdb->get_var($wpdb->prepare(
            'SELECT status FROM ' . LS_Schema::table('releases') . ' WHERE id = %d', $target_id
        ));
        $state = self::target_state($target_id, is_string($status) ? $status : '', $locked);
        if (!$state['valid'] && !$locked && $target_id > 0) {
            update_option('ls_import_target', array('release_id' => 0, 'locked' => false), false);
        }
        return $state;
    }

    /** Set or clear the import destination; only a currently editable draft is accepted. */
    public static function set_active_target_data(int $release_id): bool {
        $current = get_option('ls_import_target', array());
        $locked = is_array($current) && !empty($current['locked']);
        if ($locked) { return false; }
        if ($release_id === 0) {
            update_option('ls_import_target', array('release_id' => 0, 'locked' => false), false);
            return true;
        }
        if ($release_id < 1) { return false; }
        global $wpdb;
        $status = $wpdb->get_var($wpdb->prepare(
            'SELECT status FROM ' . LS_Schema::table('releases') . ' WHERE id = %d', $release_id
        ));
        $state = self::target_state($release_id, is_string($status) ? $status : '', false);
        if (!$state['valid']) { return false; }
        update_option('ls_import_target', array('release_id' => $release_id, 'locked' => false), false);
        return true;
    }

    /** Internal lifecycle hook for the future importer to freeze/unfreeze target changes. */
    public static function set_target_import_lock(bool $locked): bool {
        $current = get_option('ls_import_target', array());
        if (!is_array($current)) { $current = array(); }
        $release_id = isset($current['release_id']) ? (int)$current['release_id'] : 0;
        if ($locked) {
            $snapshot = self::active_target_snapshot();
            if (empty($snapshot['valid'])) { return false; }
        }
        update_option('ls_import_target', array('release_id' => $release_id, 'locked' => $locked), false);
        return true;
    }

    /** Admin-post endpoint for selecting or clearing the import target. */
    public static function set_import_target(): void {
        if (!current_user_can('manage_options')) { wp_die('Access denied.'); }
        check_admin_referer('ls_import_set_target');
        $release_id = isset($_POST['ls_target_release']) ? absint($_POST['ls_target_release']) : 0;
        $notice = self::set_active_target_data($release_id) ? 'target_updated' : 'target_update_failed';
        wp_safe_redirect(add_query_arg(array(
            'page' => 'legion-strategium-import-readiness',
            'ls_import_notice' => $notice,
        ), admin_url('admin.php')));
        exit;
    }

    /** Validate and create a new draft from a published source release. */
    public static function prepare_draft_data(int $source_release_id, string $version): bool {
        $version = trim($version);
        if ($source_release_id < 1 || !self::valid_draft_version($version)) { return false; }
        global $wpdb;
        $source_status = $wpdb->get_var($wpdb->prepare(
            'SELECT status FROM ' . LS_Schema::table('releases') . ' WHERE id = %d', $source_release_id
        ));
        if ($source_status !== 'published') { return false; }
        // Existing lifecycle code performs the transactional catalogue clone and
        // remaps faction relationships. It deliberately does not copy armies/battles.
        return LS_Armoury::clone_release_data($source_release_id, $version);
    }

    /** Pure validation shared by the form and tests. */
    public static function valid_draft_version(string $version): bool {
        return $version !== '' && strlen($version) <= 80
            && (bool)preg_match('/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/', $version);
    }

    /** Admin-post endpoint for explicit draft preparation. */
    public static function prepare_draft_release(): void {
        if (!current_user_can('manage_options')) { wp_die('Access denied.'); }
        check_admin_referer('ls_import_prepare_draft');
        $source = isset($_POST['ls_source_release']) ? absint($_POST['ls_source_release']) : 0;
        $version = isset($_POST['ls_draft_version']) && is_string($_POST['ls_draft_version'])
            ? sanitize_text_field(wp_unslash($_POST['ls_draft_version'])) : '';
        $notice = self::prepare_draft_data($source, $version) ? 'draft_prepared' : 'draft_prepare_failed';
        wp_safe_redirect(add_query_arg(array(
            'page' => 'legion-strategium-import-readiness',
            'ls_import_notice' => $notice,
        ), admin_url('admin.php')));
        exit;
    }

    public static function render(): void {
        if (!current_user_can('manage_options')) { wp_die(esc_html__('Access denied.', 'legion-strategium')); }
        $snapshot = self::database_snapshot();
        echo '<div class="wrap"><h1>Import Readiness</h1>';
        echo '<p>This page audits the current Strategium database. Draft preparation is an explicit, nonce-protected action; the inventory and analysis sections remain read-only.</p>';
        if (isset($_GET['ls_import_notice']) && is_string($_GET['ls_import_notice'])) {
            $notice = sanitize_key(wp_unslash($_GET['ls_import_notice']));
            $messages = array(
                'draft_prepared' => 'A new draft release was prepared from the selected published release. Historical records were not changed; armies and battles were not copied.',
                'draft_prepare_failed' => 'Draft preparation failed. Check that the source is published, the version is valid and unique, and the source catalogue is intact.',
                'target_updated' => 'The import target selection was updated.',
                'target_update_failed' => 'The import target was not changed. Select an existing draft and ensure no import is in progress.',
            );
            if (isset($messages[$notice])) { echo '<div class="notice notice-' . ($notice === 'draft_prepared' ? 'success' : 'error') . '"><p>' . esc_html($messages[$notice]) . '</p></div>'; }
        }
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
        $record_audit = self::record_audit_snapshot();
        echo '<h2>Individual record audit</h2>';
        echo '<p>Read-only classification of catalogue records. Repeated slugs across releases are treated as possible release lineage, not automatically as duplicates.</p>';
        echo '<table class="widefat striped"><thead><tr><th>Classification</th><th>Records</th></tr></thead><tbody>';
        foreach ($record_audit['summary'] as $key => $count) {
            echo '<tr><td>' . esc_html(ucwords(str_replace('_', ' ', $key))) . '</td><td>' . (int)$count . '</td></tr>';
        }
        echo '</tbody></table>';
        echo '<p><strong>Total catalogue records audited:</strong> ' . (int)$record_audit['total'] . '</p>';
        echo '<details><summary>Show individual record findings</summary><table class="widefat striped"><thead><tr><th>Type</th><th>Record</th><th>Release ID</th><th>Slug</th><th>Classification</th><th>Reason</th></tr></thead><tbody>';
        foreach ($record_audit['records'] as $record) {
            echo '<tr><td>' . esc_html(ucfirst($record['type'])) . '</td><td>' . esc_html($record['title']) . ' (#' . (int)$record['id'] . ')</td><td>' . (int)$record['release_id'] . '</td><td>' . esc_html($record['slug']) . '</td><td>' . esc_html(ucwords(str_replace('_', ' ', $record['classification']))) . '</td><td>' . esc_html($record['classification_reason']) . '</td></tr>';
        }
        echo '</tbody></table></details>';
        $reuse = self::reuse_analysis_snapshot();
        echo '<h2>Cross-release record reuse analysis</h2>';
        echo '<p>' . esc_html($reuse['note']) . '</p>';
        echo '<p><strong>Matching identity groups requiring review:</strong> ' . (int)$reuse['total_groups'] . '</p>';
        if ($reuse['groups']) {
            echo '<table class="widefat striped"><thead><tr><th>Type</th><th>Slug</th><th>Release IDs</th><th>Records</th><th>Decision</th></tr></thead><tbody>';
            foreach ($reuse['groups'] as $group) {
                echo '<tr><td>' . esc_html(ucfirst($group['type'])) . '</td><td>' . esc_html($group['slug']) . '</td><td>' . esc_html(implode(', ', $group['release_ids'])) . '</td><td>' . (int)$group['record_count'] . '</td><td>Manual content comparison required</td></tr>';
            }
            echo '</tbody></table>';
        } else {
            echo '<p>No cross-release matching identities were found.</p>';
        }
        echo '<p><strong>Automatically approved for reuse:</strong> 0. No records have been copied or modified.</p>';
        echo '<h2>Draft release preparation</h2>';
        echo '<p>Create a new, independent draft from a published source release. The source remains unchanged; catalogue records are copied into the new release with faction links remapped. Existing armies and battles are never copied.</p>';
        $published_sources = array_values(array_filter($snapshot['releases'], static function ($release) { return $release['status'] === 'published'; }));
        if ($published_sources) {
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
            echo '<input type="hidden" name="action" value="ls_import_prepare_draft">' . wp_nonce_field('ls_import_prepare_draft', '_wpnonce', true, false);
            echo '<p><label>Published source release <select name="ls_source_release" required>';
            foreach ($published_sources as $source) {
                echo '<option value="' . (int)$source['id'] . '">' . esc_html($source['edition_title'] . ' — ' . $source['version'] . ' (ID ' . (int)$source['id'] . ')') . '</option>';
            }
            echo '</select></label> &nbsp; <label>New draft version <input type="text" name="ls_draft_version" maxlength="80" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" placeholder="2026-5" required></label> <button class="button button-primary">Prepare draft release</button></p>';
            echo '</form>';
        } else {
            echo '<p>No published release is available to use as a source.</p>';
        }
        $drafts = array_values(array_filter($snapshot['releases'], static function ($release) { return $release['status'] === 'draft'; }));
        echo '<h3>Existing draft releases</h3>';
        if ($drafts) {
            echo '<table class="widefat striped"><thead><tr><th>Edition / version</th><th>Release ID</th><th>Catalogue records</th><th>Armies</th><th>Readiness</th></tr></thead><tbody>';
            foreach ($drafts as $draft) {
                $catalogue_count = array_sum(array_intersect_key($draft['counts'], array_flip(self::CATALOGUE_TABLES)));
                echo '<tr><td>' . esc_html($draft['edition_title'] . ' — ' . $draft['version']) . '</td><td>' . (int)$draft['id'] . '</td><td>' . (int)$catalogue_count . '</td><td>' . (int)$draft['counts']['armies'] . '</td><td>' . esc_html($draft['classification_label']) . '</td></tr>';
            }
            echo '</tbody></table>';
        } else {
            echo '<p>No draft releases currently exist.</p>';
        }
        $target = self::active_target_snapshot();
        echo '<h3>Active import target</h3>';
        if (!empty($target['valid'])) {
            echo '<p><strong>Selected draft release ID:</strong> ' . (int)$target['target_id'] . ' — validated against its current database status.</p>';
        } else {
            echo '<p><strong>No valid active target.</strong> ' . esc_html($target['reason']) . '</p>';
        }
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '">';
        echo '<input type="hidden" name="action" value="ls_import_set_target">' . wp_nonce_field('ls_import_set_target', '_wpnonce', true, false);
        echo '<label>Import destination <select name="ls_target_release"><option value="0">— No active target —</option>';
        foreach ($drafts as $draft) {
            echo '<option value="' . (int)$draft['id'] . '"' . selected(!empty($target['valid']) ? (int)$target['target_id'] : 0, (int)$draft['id'], false) . '>' . esc_html($draft['edition_title'] . ' — ' . $draft['version'] . ' (ID ' . (int)$draft['id'] . ')') . '</option>';
        }
        echo '</select></label> <button class="button button-primary"' . (!empty($target['locked']) ? ' disabled' : '') . '>Set import target</button></form>';
        echo '<p>Only draft releases can be selected. The target is revalidated against the live release status whenever it is read; if it is published, retired or missing, it is invalidated. Target changes are blocked while the importer holds its lock. Selecting a target does not start an import. The importer is not yet implemented, so no import lock is currently active.</p>';
        echo '<h2>Classification limitations</h2><ul><li>Release status and army/battle dependencies can identify protected historical releases.</li><li>Record counts alone cannot prove that individual records are test data or duplicates.</li><li>Unreferenced drafts and retired releases are review candidates only, never automatic cleanup candidates.</li><li>Individual record-level duplicate and test-data classification requires a separate content/provenance audit.</li></ul>';
        echo '<h2>Import safety notes</h2><ul><li>Published releases are treated as historical and must not be overwritten.</li><li>Army and battle records remain attached to their original release.</li><li>New imported content should be staged into a fresh draft release.</li><li>No cleanup or deletion is performed by this report.</li></ul></div>';
    }
}
