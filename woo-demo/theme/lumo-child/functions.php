<?php
/**
 * Lumo Child: Storefront child theme for the WooCommerce portfolio demo.
 */

defined( 'ABSPATH' ) || exit;

/**
 * Hero banner on the front page (the Shop page is used as the front page).
 */
add_action( 'storefront_before_content', function () {
	if ( ! is_front_page() ) {
		return;
	}
	?>
	<section class="lumo-hero">
		<h1>Freshly roasted specialty coffee</h1>
		<p>Small-batch beans roasted every week and shipped across Slovakia and Czechia.</p>
		<a class="button" href="#main">Shop coffee</a>
		<div class="lumo-usps">
			<span>Free shipping over &euro;39</span>
			<span>Roasted to order</span>
			<span>Choose your grind</span>
		</div>
	</section>
	<?php
} );

/**
 * Replace the Storefront footer credit with a clear demo notice.
 */
add_action( 'init', function () {
	remove_action( 'storefront_footer', 'storefront_credit', 20 );
} );

add_action( 'storefront_footer', function () {
	echo '<div class="lumo-demo-note">Lumo Roastery is a fictional portfolio demo store. Nothing here is for sale.</div>';
}, 20 );

/**
 * Full-width layout: the blog sidebar (Recent Posts, Archives...) adds nothing to a shop.
 */
add_action( 'get_header', function () {
	remove_action( 'storefront_sidebar', 'storefront_get_sidebar', 10 );
} );
add_filter( 'body_class', function ( $classes ) {
	$classes[] = 'storefront-full-width-content';
	return $classes;
} );

/**
 * Four products per row, 12 per page.
 */
add_filter( 'loop_shop_columns', fn() => 4 );
add_filter( 'loop_shop_per_page', fn() => 12 );
