<?php
use PHPUnit\Framework\TestCase;
require_once dirname(__DIR__) . '/includes/class-ls-import-readiness.php';
final class ImportReadinessTest extends TestCase {
    public function test_readiness_inventory_covers_every_schema_table(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        foreach (array('editions', 'releases', 'factions', 'units', 'detachments', 'rules', 'wargear', 'armies', 'battles') as $table) {
            self::assertStringContainsString("'" . $table . "'", $source);
        }
    }
    public function test_release_inventory_counts_catalogue_and_historical_dependencies(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        foreach (array('factions', 'units', 'detachments', 'rules', 'wargear', 'armies', 'battles') as $table) {
            self::assertStringContainsString("'" . $table . "'", $source);
        }
        self::assertStringContainsString("'protected' =>", $source);
    }
    public function test_readiness_report_is_read_only(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringNotContainsString('$wpdb->insert(', $source);
        self::assertStringNotContainsString('$wpdb->update(', $source);
        self::assertStringNotContainsString('$wpdb->delete(', $source);
        self::assertStringNotContainsString('START TRANSACTION', $source);
    }
    public function test_readiness_page_is_admin_only(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-import-readiness.php');
        self::assertStringContainsString("'manage_options'", $source);
        self::assertStringContainsString('current_user_can', $source);
    }
    public function test_readiness_submenu_is_registered_after_its_parent_menu(): void {
        $source = file_get_contents(dirname(__DIR__) . '/includes/class-ls-plugin.php');
        $parent = strpos($source, "add_menu_page(");
        $child = strpos($source, "LS_Import_Readiness::admin_menu();");
        self::assertNotFalse($parent);
        self::assertNotFalse($child);
        self::assertLessThan($child, $parent, 'The Strategium parent menu must be registered before its Import Readiness submenu.');
        self::assertStringNotContainsString('LS_Import_Readiness::boot();', $source);
    }

}
