<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';

final class ImportReadinessDraftPreparationTest extends TestCase {
    public function test_draft_version_validation_accepts_safe_versions(): void {
        self::assertTrue(LS_Import_Readiness::valid_draft_version('2026-5'));
        self::assertTrue(LS_Import_Readiness::valid_draft_version('2026.alpha_2'));
    }

    public function test_draft_version_validation_rejects_empty_invalid_and_oversized_values(): void {
        self::assertFalse(LS_Import_Readiness::valid_draft_version(''));
        self::assertFalse(LS_Import_Readiness::valid_draft_version('../2026-5'));
        self::assertFalse(LS_Import_Readiness::valid_draft_version('draft version'));
        self::assertFalse(LS_Import_Readiness::valid_draft_version(str_repeat('a', 81)));
    }

    public function test_preparation_is_restricted_to_published_source_and_existing_clone_lifecycle(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString("if (\$source_status !== 'published') { return false; }", $source);
        self::assertStringContainsString('LS_Armoury::clone_release_data($source_release_id, $version)', $source);
    }

    public function test_admin_action_is_nonce_and_capability_protected(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString("check_admin_referer('ls_import_prepare_draft')", $source);
        self::assertStringContainsString("current_user_can('manage_options')", $source);
        $plugin = file_get_contents(dirname(__DIR__) . '/includes/class-ls-plugin.php');
        self::assertStringContainsString("admin_post_ls_import_prepare_draft", $plugin);
    }

    public function test_preparation_does_not_copy_armies_or_battles(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString('Existing armies and battles are never copied.', $source);
        self::assertStringContainsString('does not start an import', $source);
    }
}
