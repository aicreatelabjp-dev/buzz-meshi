<?php
/**
 * Plugin Name: BUZZ MESHI Score Block
 * Description: BUZZスコアウィジェット — ノーマル/メガ/ギガ/テラ の4段階評価を六角形レーダーチャートで表示
 * Version: 1.0.0
 * Author: BUZZ MESHI
 * Text Domain: buzz-score-block
 */

if ( ! defined( 'ABSPATH' ) ) {
    exit;
}

function buzz_score_block_init() {
    register_block_type( __DIR__ . '/build' );
}
add_action( 'init', 'buzz_score_block_init' );
