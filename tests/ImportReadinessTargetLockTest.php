<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';

final class ImportReadinessTargetLockTest extends TestCase {
    public function test_valid_draft_is_accepted_as_target(): void {
        $state = LS_Import_Readiness::target_state(42, 'draft');
        self::assertTrue($state['valid']);
        self::assertSame(42, $state['target_id']);
        self::assertFalse($state['locked']);
    }

    public function test_published_retired_and_missing_releases_are_rejected(): void {
        self::assertFalse(LS_Import_Readiness::target_state(42, 'published')['valid']);
        self::assertFalse(LS_Import_Readiness::target_state(42, 'retired')['valid']);
        self::assertFalse(LS_Import_Readiness::target_state(42, '')['valid']);
    }

    public function test_empty_target_is_a_valid_unselected_state(): void {
        $state = LS_Import_Readiness::target_state(0, '');
        self::assertFalse($state['valid']);
        self::assertSame(0, $state['target_id']);
        self::assertStringContainsString('No import target', $state['reason']);
    }

    public function test_locked_import_blocks_target_changes_even_when_release_is_draft(): void {
        $state = LS_Import_Readiness::target_state(42, 'draft', true);
        self::assertTrue($state['valid']);
        self::assertTrue($state['locked']);
        self::assertSame(42, $state['target_id']);
        self::assertStringContainsString('in progress', $state['reason']);
    }

    public function test_admin_target_action_is_nonce_and_capability_protected(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString("check_admin_referer('ls_import_set_target')", $source);
        self::assertStringContainsString("current_user_can('manage_options')", $source);
        $plugin = file_get_contents(dirname(__DIR__) . '/includes/class-ls-plugin.php');
        self::assertStringContainsString("admin_post_ls_import_set_target", $plugin);
    }

    public function test_target_is_revalidated_and_lock_is_checked_before_switching(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString("SELECT status FROM ' . LS_Schema::table('releases') . ' WHERE id = %d", $source);
        self::assertStringContainsString('if ($locked) { return false; }', $source);
        self::assertStringContainsString("'locked' => \$locked", $source);
    }
}
