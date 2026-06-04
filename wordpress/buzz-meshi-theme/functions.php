<?php
/**
 * BUZZ MESHI テーマ functions.php
 */

if ( ! defined( 'ABSPATH' ) ) exit;

/* ── スタイル・スクリプト読み込み ─────────────────────────────────────── */
function buzz_meshi_enqueue() {
    // Google Fonts
    wp_enqueue_style(
        'buzz-meshi-fonts',
        'https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700;900&family=Bebas+Neue&family=Space+Grotesk:wght@400;700&display=swap',
        [],
        null
    );

    // 親テーマスタイル
    wp_enqueue_style(
        'parent-style',
        get_template_directory_uri() . '/style.css',
        [],
        wp_get_theme( 'twentytwentyfour' )->get('Version')
    );

    // 子テーマスタイル
    wp_enqueue_style(
        'buzz-meshi-style',
        get_stylesheet_directory_uri() . '/style.css',
        [ 'parent-style' ],
        wp_get_theme()->get('Version')
    );

    // Chart.js CDN（BUZZスコアレーダーチャート用）
    wp_enqueue_script(
        'chartjs',
        'https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js',
        [],
        '4',
        true  // フッター読み込み
    );
}
add_action( 'wp_enqueue_scripts', 'buzz_meshi_enqueue' );

/* ── OGP メタタグ ──────────────────────────────────────────────────────── */
function buzz_meshi_ogp() {
    if ( ! is_singular() ) return;

    global $post;
    $title       = get_the_title();
    $description = get_the_excerpt() ?: wp_trim_words( get_the_content(), 50 );
    $url         = get_permalink();
    $image       = get_the_post_thumbnail_url( $post->ID, 'large' ) ?: get_site_icon_url();

    echo '<meta property="og:type"        content="article" />' . "\n";
    echo '<meta property="og:title"       content="' . esc_attr( $title ) . '" />' . "\n";
    echo '<meta property="og:description" content="' . esc_attr( $description ) . '" />' . "\n";
    echo '<meta property="og:url"         content="' . esc_url( $url ) . '" />' . "\n";
    echo '<meta property="og:image"       content="' . esc_url( $image ) . '" />' . "\n";
    echo '<meta name="twitter:card"       content="summary_large_image" />' . "\n";
}
add_action( 'wp_head', 'buzz_meshi_ogp' );

/* ── レシピ構造化データ（JSON-LD） ─────────────────────────────────────── */
function buzz_meshi_recipe_schema() {
    if ( ! is_singular( 'post' ) ) return;

    $post_id     = get_the_ID();
    $title       = get_the_title();
    $description = get_the_excerpt();
    $image       = get_the_post_thumbnail_url( $post_id, 'large' );
    $date        = get_the_date( 'c' );
    $modified    = get_the_modified_date( 'c' );

    // カスタムフィールドからレシピデータを取得（Python側がpost meta経由で保存）
    $cook_time   = get_post_meta( $post_id, '_bm_cooking_time', true );
    $cost        = get_post_meta( $post_id, '_bm_cost_estimate', true );

    if ( ! $cook_time ) return;  // レシピ記事でない場合はスキップ

    $schema = [
        '@context'     => 'https://schema.org',
        '@type'        => 'Recipe',
        'name'         => $title,
        'description'  => $description,
        'datePublished'=> $date,
        'dateModified' => $modified,
        'image'        => $image ? [ $image ] : [],
        'totalTime'    => "PT{$cook_time}M",
        'author'       => [ '@type' => 'Organization', 'name' => 'BUZZ MESHI' ],
        'publisher'    => [ '@type' => 'Organization', 'name' => 'BUZZ MESHI', 'url' => home_url() ],
    ];

    if ( $cost ) {
        $schema['nutrition'] = [ '@type' => 'NutritionInformation' ];
    }

    echo '<script type="application/ld+json">' . wp_json_encode( $schema, JSON_UNESCAPED_UNICODE ) . '</script>' . "\n";
}
add_action( 'wp_head', 'buzz_meshi_recipe_schema' );

/* ── テーマサポート設定 ────────────────────────────────────────────────── */
function buzz_meshi_setup() {
    add_theme_support( 'post-thumbnails' );
    add_theme_support( 'title-tag' );
    add_theme_support( 'html5', [ 'search-form', 'comment-form', 'gallery', 'caption' ] );
    add_theme_support( 'editor-color-palette', [
        [ 'name' => 'ネオンオレンジ', 'slug' => 'neon-orange', 'color' => '#FF6B35' ],
        [ 'name' => 'ホットイエロー', 'slug' => 'hot-yellow',  'color' => '#FFD23F' ],
        [ 'name' => 'ネオンピンク',   'slug' => 'neon-pink',   'color' => '#FF2D7B' ],
        [ 'name' => 'ミッドナイト',   'slug' => 'midnight',    'color' => '#0D0D0D' ],
        [ 'name' => 'チャコール',     'slug' => 'charcoal',    'color' => '#1A1A2E' ],
        [ 'name' => 'ライム',         'slug' => 'lime',        'color' => '#7ED957' ],
    ] );
}
add_action( 'after_setup_theme', 'buzz_meshi_setup' );
