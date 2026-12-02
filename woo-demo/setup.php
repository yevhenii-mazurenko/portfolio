<?php
/**
 * One-shot store setup for the Lumo Roastery demo (run by the Playground blueprint).
 * Reads /wordpress/lumo-data/products.json and draws the product images itself.
 */
require_once '/wordpress/wp-load.php';
require_once ABSPATH . 'wp-admin/includes/image.php';

$data_dir = '/wordpress/lumo-data';
$products = json_decode( file_get_contents( "$data_dir/products.json" ), true );

/* --- Store settings ---------------------------------------------------- */
update_option( 'blogname', 'Lumo Roastery' );
update_option( 'blogdescription', 'Specialty coffee demo store' );
update_option( 'woocommerce_currency', 'EUR' );
update_option( 'woocommerce_currency_pos', 'right_space' );
update_option( 'woocommerce_price_decimal_sep', ',' );
update_option( 'woocommerce_price_thousand_sep', ' ' );
update_option( 'woocommerce_default_country', 'SK' );
update_option( 'woocommerce_store_city', 'Bratislava' );
update_option( 'woocommerce_allowed_countries', 'specific' );
update_option( 'woocommerce_specific_allowed_countries', array( 'SK', 'CZ' ) );
update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'woocommerce_store_pages_only', 'no' );
update_option( 'woocommerce_onboarding_profile', array( 'skipped' => true ) );

/* --- Classic cart / checkout (so custom hooks render) ------------------ */
foreach ( array( 'cart' => '[woocommerce_cart]', 'checkout' => '[woocommerce_checkout]' ) as $page => $shortcode ) {
	$id = wc_get_page_id( $page );
	if ( $id > 0 ) {
		wp_update_post( array( 'ID' => $id, 'post_content' => "<!-- wp:shortcode -->$shortcode<!-- /wp:shortcode -->" ) );
	}
}

/* --- Shop as the front page ------------------------------------------- */
update_option( 'show_on_front', 'page' );
update_option( 'page_on_front', wc_get_page_id( 'shop' ) );

/* --- Categories ---------------------------------------------------------- */
$cats = array(
	'coffee-beans' => 'Coffee beans',
	'brewing-gear' => 'Brewing gear',
	'accessories'  => 'Accessories',
);
$cat_ids = array();
foreach ( $cats as $slug => $name ) {
	$term = term_exists( $slug, 'product_cat' ) ?: wp_insert_term( $name, 'product_cat', array( 'slug' => $slug ) );
	$cat_ids[ $slug ] = (int) $term['term_id'];
}
wp_delete_term( (int) get_option( 'default_product_cat' ), 'product_cat' ); // drop "Uncategorized" if empty

/* --- Product images: simple branded SVG illustrations ------------------ */
function lumo_svg( $p ) {
	$head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800"><rect width="800" height="800" fill="#f7f1e8"/>';
	$font = 'font-family="Arial" text-anchor="middle"';
	$c    = $p['color'];
	if ( 'coffee-beans' === $p['category'] ) {
		$lines = strlen( $p['name'] ) > 14 ? explode( ' ', $p['name'], 2 ) : array( $p['name'] );
		$label = '';
		foreach ( $lines as $i => $t ) {
			$label .= sprintf( '<text x="400" y="%d" font-size="44" font-weight="700" fill="#2b1d14" %s>%s</text>', 430 + $i * 52, $font, esc_html( $t ) );
		}
		return $head . "<circle cx=\"400\" cy=\"420\" r=\"330\" fill=\"$c\" opacity=\".18\"/>"
			. "<path d=\"M250 170 L550 170 L590 680 Q590 700 570 700 L230 700 Q210 700 210 680 Z\" fill=\"$c\"/>"
			. '<rect x="250" y="140" width="300" height="50" rx="8" fill="#2b1d14"/><rect x="270" y="330" width="260" height="230" rx="16" fill="#fffaf2"/>'
			. "<text x=\"400\" y=\"380\" font-size=\"26\" letter-spacing=\"6\" fill=\"#c8813a\" $font>LUMO</text>$label"
			. "<text x=\"400\" y=\"640\" font-size=\"24\" fill=\"#fffaf2\" $font>250 g &#183; specialty coffee</text></svg>";
	}
	$icons = array(
		'dripper' => '<path d="M260 300 L540 300 L450 520 L350 520 Z" fill="C"/><rect x="300" y="520" width="200" height="30" rx="10" fill="C"/><rect x="230" y="560" width="340" height="40" rx="12" fill="#2b1d14"/>',
		'kettle'  => '<rect x="270" y="330" width="260" height="280" rx="40" fill="C"/><path d="M530 400 Q640 380 650 250" stroke="C" stroke-width="28" fill="none" stroke-linecap="round"/><rect x="330" y="290" width="140" height="50" rx="20" fill="#2b1d14"/>',
		'grinder' => '<rect x="320" y="330" width="160" height="300" rx="30" fill="C"/><rect x="300" y="290" width="200" height="50" rx="16" fill="#2b1d14"/><path d="M400 290 L400 200 L540 200" stroke="#2b1d14" stroke-width="18" fill="none"/><circle cx="550" cy="200" r="24" fill="#c8813a"/>',
		'mug'     => '<rect x="270" y="320" width="230" height="280" rx="30" fill="C"/><path d="M500 380 Q590 380 590 460 Q590 540 500 540" stroke="C" stroke-width="34" fill="none"/><path d="M330 290 Q350 250 330 210 M390 290 Q410 250 390 210 M450 290 Q470 250 450 210" stroke="#c8813a" stroke-width="10" fill="none" stroke-linecap="round"/>',
		'filters' => '<path d="M280 280 L520 280 L460 560 L340 560 Z" fill="C" stroke="#c8b08f" stroke-width="6"/><path d="M300 310 L500 310 L445 540 L355 540 Z" fill="#fffaf2" stroke="#c8b08f" stroke-width="4"/>',
	);
	return $head . '<circle cx="400" cy="430" r="300" fill="#c8813a" opacity=".12"/>' . str_replace( '"C"', "\"$c\"", $icons[ $p['icon'] ] )
		. sprintf( '<text x="400" y="700" font-size="34" font-weight="700" fill="#2b1d14" %s>%s</text></svg>', $font, esc_html( $p['name'] ) );
}

/* --- Products ------------------------------------------------------------ */
$coffee_desc = '<p>Single-batch roasted in small lots and shipped within 48 hours of roasting. Choose your grind on the product page, or get whole beans for the freshest cup.</p>'
	. '<ul><li><strong>Origin:</strong> %s</li><li><strong>Tasting notes:</strong> %s</li><li><strong>Weight:</strong> 250 g</li></ul>';
$uploads     = wp_upload_dir();
foreach ( $products as $i => $p ) {
	$is_coffee = 'coffee-beans' === $p['category'];
	$p['sku']         = sprintf( 'LUMO-%03d', $i + 1 );
	$p['stock']       = 25 + ( ( $i + 1 ) * 7 ) % 40;
	$p['weight']      = $is_coffee ? '0.25' : '0.6';
	$p['short']       = $is_coffee ? "{$p['origin']}. Tasting notes: {$p['notes']}." : 'Demo brewing equipment.';
	$p['description'] = $is_coffee ? sprintf( $coffee_desc, $p['origin'], $p['notes'] ) : '<p>Hand-picked brewing equipment that we use in our own tasting room. Demo product.</p>';

	$product = new WC_Product_Simple();
	$product->set_name( $p['name'] );
	$product->set_slug( $p['slug'] );
	$product->set_sku( $p['sku'] );
	$product->set_regular_price( $p['price'] );
	if ( ! empty( $p['sale_price'] ) ) {
		$product->set_sale_price( $p['sale_price'] );
	}
	$product->set_short_description( $p['short'] );
	$product->set_description( $p['description'] );
	$product->set_category_ids( array( $cat_ids[ $p['category'] ] ) );
	$product->set_manage_stock( true );
	$product->set_stock_quantity( $p['stock'] );
	$product->set_weight( $p['weight'] );
	$product->set_featured( ! empty( $p['featured'] ) );
	$id = $product->save();

	if ( ! empty( $p['tags'] ) ) {
		wp_set_object_terms( $id, $p['tags'], 'product_tag' );
	}

	// Copy the SVG into uploads and register it as the product image.
	$file = $uploads['path'] . '/' . $p['slug'] . '.svg';
	file_put_contents( $file, lumo_svg( $p ) );
	$att = wp_insert_attachment( array(
		'post_mime_type' => 'image/svg+xml',
		'post_title'     => $p['name'],
		'post_status'    => 'inherit',
	), $file, $id );
	update_post_meta( $att, '_wp_attachment_metadata', array(
		'width'  => 800,
		'height' => 800,
		'file'   => _wp_relative_upload_path( $file ),
		'sizes'  => array(),
	) );
	set_post_thumbnail( $id, $att );
}

/* --- Shipping: SK + CZ zone with flat rate and free shipping ----------- */
$zone = new WC_Shipping_Zone();
$zone->set_zone_name( 'Slovakia & Czechia' );
$zone->add_location( 'SK', 'country' );
$zone->add_location( 'CZ', 'country' );
$zone->save();
$flat = $zone->add_shipping_method( 'flat_rate' );
update_option( "woocommerce_flat_rate_{$flat}_settings", array( 'title' => 'Courier (1-2 days)', 'cost' => '3.90', 'tax_status' => 'none' ) );
$free = $zone->add_shipping_method( 'free_shipping' );
update_option( "woocommerce_free_shipping_{$free}_settings", array( 'title' => 'Free shipping', 'requires' => 'min_amount', 'min_amount' => '39' ) );

/* --- Payments: demo-safe offline methods only -------------------------- */
update_option( 'woocommerce_cod_settings', array( 'enabled' => 'yes', 'title' => 'Cash on delivery' ) );
update_option( 'woocommerce_bacs_settings', array( 'enabled' => 'yes', 'title' => 'Bank transfer' ) );

/* --- Clean up demo content --------------------------------------------- */
wp_delete_post( 1, true ); // "Hello world!"
wp_delete_post( 2, true ); // "Sample Page"
flush_rewrite_rules();

echo 'Lumo Roastery ready: ' . count( $products ) . " products\n";
