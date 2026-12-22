<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';

final class ImportReadinessRecordAuditTest extends TestCase {
    public function test_published_record_is_always_protected(): void {
        $result = LS_Import_Readiness::classify_record('published', 0, 'tactical-squad', 'Tactical Squad', true);
        self::assertSame('protected_historical', $result['key']);
    }

    public function test_record_in_release_with_army_dependency_is_protected(): void {
        $result = LS_Import_Readiness::classify_record('retired', 1, 'tactical-squad', 'Tactical Squad', true);
        self::assertSame('protected_historical', $result['key']);
    }

    public function test_missing_record_fields_require_review(): void {
        $result = LS_Import_Readiness::classify_record('draft', 0, '', 'Unnamed', false);
        self::assertSame('incomplete_review', $result['key']);
    }

    public function test_cross_release_slug_match_is_review_not_duplicate_deletion(): void {
        $result = LS_Import_Readiness::classify_record('retired', 0, 'tactical-squad', 'Tactical Squad', true, true);
        self::assertSame('repeated_across_releases_review', $result['key']);
    }

    public function test_complete_unmatched_record_remains_catalogue_record(): void {
        $result = LS_Import_Readiness::classify_record('draft', 0, 'tactical-squad', 'Tactical Squad', true);
        self::assertSame('catalogue_record', $result['key']);
    }

    public function test_no_record_classification_can_authorise_cleanup(): void {
        foreach (array(
            array('published', 0, 'x', 'X', true, false),
            array('draft', 0, '', 'X', false, false),
            array('retired', 0, 'x', 'X', true, true),
        ) as $args) {
            $result = LS_Import_Readiness::classify_record(...$args);
            self::assertArrayNotHasKey('cleanup_candidate', $result);
        }
    }
}
