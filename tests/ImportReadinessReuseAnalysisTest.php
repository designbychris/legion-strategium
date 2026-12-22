<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';

final class ImportReadinessReuseAnalysisTest extends TestCase {
    public function test_matching_type_and_slug_across_releases_is_grouped(): void {
        $groups = LS_Import_Readiness::build_reuse_groups(array(
            array('type'=>'units','id'=>4,'release_id'=>1,'slug'=>'tactical-squad','title'=>'Tactical Squad'),
            array('type'=>'units','id'=>9,'release_id'=>3,'slug'=>'tactical-squad','title'=>'Tactical Squad'),
        ));
        self::assertCount(1, $groups);
        self::assertSame(array(1, 3), $groups[0]['release_ids']);
        self::assertSame(2, $groups[0]['record_count']);
    }

    public function test_same_slug_in_different_record_types_is_not_grouped(): void {
        $groups = LS_Import_Readiness::build_reuse_groups(array(
            array('type'=>'units','id'=>4,'release_id'=>1,'slug'=>'power-fist'),
            array('type'=>'wargear','id'=>9,'release_id'=>3,'slug'=>'power-fist'),
        ));
        self::assertCount(0, $groups);
    }

    public function test_same_release_repetition_is_not_cross_release_reuse(): void {
        $groups = LS_Import_Readiness::build_reuse_groups(array(
            array('type'=>'units','id'=>4,'release_id'=>1,'slug'=>'tactical-squad'),
            array('type'=>'units','id'=>5,'release_id'=>1,'slug'=>'tactical-squad'),
        ));
        self::assertCount(0, $groups);
    }

    public function test_reuse_is_never_automatically_approved(): void {
        $groups = LS_Import_Readiness::build_reuse_groups(array(
            array('type'=>'rules','id'=>4,'release_id'=>1,'slug'=>'deep-strike'),
            array('type'=>'rules','id'=>9,'release_id'=>3,'slug'=>'deep-strike'),
        ));
        self::assertFalse($groups[0]['reuse_candidate']);
        self::assertSame('lineage_review', $groups[0]['review_status']);
    }

    public function test_empty_identity_fields_are_ignored(): void {
        $groups = LS_Import_Readiness::build_reuse_groups(array(
            array('type'=>'units','id'=>4,'release_id'=>1,'slug'=>''),
            array('type'=>'units','id'=>9,'release_id'=>3,'slug'=>''),
        ));
        self::assertCount(0, $groups);
    }
}
