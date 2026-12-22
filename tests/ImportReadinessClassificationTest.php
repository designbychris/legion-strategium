<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';

final class ImportReadinessClassificationTest extends TestCase {
    public function test_published_release_is_always_historical_and_protected(): void {
        $result = LS_Import_Readiness::classify_release('published', array('armies' => 0, 'battles' => 0));
        self::assertSame('historical_published', $result['key']);
        self::assertFalse($result['cleanup_candidate']);
    }

    public function test_retired_release_with_army_dependency_is_historical(): void {
        $result = LS_Import_Readiness::classify_release('retired', array('armies' => 1, 'battles' => 0));
        self::assertSame('referenced_history', $result['key']);
        self::assertFalse($result['cleanup_candidate']);
    }

    public function test_unreferenced_draft_is_review_only_not_a_cleanup_candidate(): void {
        $result = LS_Import_Readiness::classify_release('draft', array('armies' => 0, 'battles' => 0));
        self::assertSame('unreferenced_draft', $result['key']);
        self::assertFalse($result['cleanup_candidate']);
    }

    public function test_unknown_status_requires_manual_review(): void {
        $result = LS_Import_Readiness::classify_release('unknown', array());
        self::assertSame('manual_review', $result['key']);
        self::assertFalse($result['cleanup_candidate']);
    }
}
