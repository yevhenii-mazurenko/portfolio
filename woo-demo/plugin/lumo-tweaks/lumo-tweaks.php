<?php
/**
 * Plugin Name: Lumo Store Tweaks
 * Description: Custom WooCommerce features for the Lumo Roastery demo: grind option, free-shipping progress bar, product badges and a same-day dispatch countdown.
 * Version:     1.0.0
 * Requires Plugins: woocommerce
 */

defined( 'ABSPATH' ) || exit;

const LUMO_FREE_SHIPPING_FROM = 39.0;   // EUR
const LUMO_DISPATCH_CUTOFF    = 14;     // hour, Europe/Bratislava
const LUMO_GRINDS             = array(
	'whole'    => 'Whole bean',
	'filter'   => 'Filter / pour-over',
	'french'   => 'French press',
	'espresso' => 'Espresso',
);

/* ---------------------------------------------------------------------------
 * 1. "Grind" option for coffee: product page -> cart -> order
 * ------------------------------------------------------------------------ */

function lumo_is_coffee( $product_id ) {
	return has_term( 'coffee-beans', 'product_cat', $product_id );
}

add_action( 'woocommerce_before_add_to_cart_button', function () {
	global $product;
	if ( ! $product || ! lumo_is_coffee( $product->get_id() ) ) {
		return;
	}
	echo '<p class="lumo-grind"><label for="lumo_grind"><strong>Grind</strong></label><br>';
	echo '<select name="lumo_grind" id="lumo_grind" style="min-width:220px;margin:.4em 0 1em">';
	foreach ( LUMO_GRINDS as $key => $label ) {
		printf( '<option value="%s">%s</option>', esc_attr( $key ), esc_html( $label ) );
	}
	echo '</select></p>';
} );

add_filter( 'woocommerce_add_cart_item_data', function ( $data, $product_id ) {
	if ( lumo_is_coffee( $product_id ) ) {
		$grind         = sanitize_key( $_POST['lumo_grind'] ?? 'whole' ); // phpcs:ignore WordPress.Security.NonceVerification
		$data['lumo_grind'] = array_key_exists( $grind, LUMO_GRINDS ) ? $grind : 'whole';
	}
	return $data;
}, 10, 2 );

add_filter( 'woocommerce_get_item_data', function ( $item_data, $cart_item ) {
	if ( ! empty( $cart_item['lumo_grind'] ) ) {
		$item_data[] = array( 'key' => 'Grind', 'value' => LUMO_GRINDS[ $cart_item['lumo_grind'] ] );
	}
	return $item_data;
}, 10, 2 );

add_action( 'woocommerce_checkout_create_order_line_item', function ( $item, $key, $values ) {
	if ( ! empty( $values['lumo_grind'] ) ) {
		$item->add_meta_data( 'Grind', LUMO_GRINDS[ $values['lumo_grind'] ] );
	}
}, 10, 3 );

/* ---------------------------------------------------------------------------
 * 2. Free-shipping progress bar on cart and checkout
 * ------------------------------------------------------------------------ */

function lumo_free_shipping_bar() {
	if ( ! WC()->cart ) {
		return;
	}
	$total = (float) WC()->cart->get_displayed_subtotal();
	$left  = max( 0, LUMO_FREE_SHIPPING_FROM - $total );
	$pct   = min( 100, round( $total / LUMO_FREE_SHIPPING_FROM * 100 ) );
	$text  = $left > 0
		? sprintf( 'Add <strong>%s</strong> more for <strong>free shipping</strong>', wc_price( $left ) )
		: '<strong>You have free shipping!</strong>';
	?>
	<div class="lumo-ship-bar" style="background:#fff;border-radius:12px;padding:1em 1.2em;margin-bottom:1.5em;box-shadow:0 2px 8px rgba(0,0,0,.06)">
		<div style="margin-bottom:.5em"><?php echo wp_kses_post( $text ); ?></div>
		<div style="background:#eadfd2;border-radius:999px;height:10px;overflow:hidden">
			<div style="width:<?php echo (int) $pct; ?>%;height:100%;background:#c8813a;transition:width .3s"></div>
		</div>
	</div>
	<?php
}
add_action( 'woocommerce_before_cart', 'lumo_free_shipping_bar' );
add_action( 'woocommerce_before_checkout_form', 'lumo_free_shipping_bar', 5 );

/* ---------------------------------------------------------------------------
 * 3. "Bestseller" / "New" badges in the product grid
 * ------------------------------------------------------------------------ */

add_action( 'woocommerce_before_shop_loop_item_title', function () {
	global $product;
	$badges = array(
		'bestseller' => array( 'Bestseller', '#2b1d14' ),
		'new'        => array( 'New', '#3f7d58' ),
	);
	foreach ( $badges as $tag => [ $label, $color ] ) {
		if ( has_term( $tag, 'product_tag', $product->get_id() ) ) {
			printf(
				'<span class="lumo-badge" style="position:absolute;top:1.6em;left:1.6em;z-index:2;background:%s;color:#fff;font-size:.75em;font-weight:700;padding:.25em .8em;border-radius:999px">%s</span>',
				esc_attr( $color ),
				esc_html( $label )
			);
			break;
		}
	}
}, 9 );

/* ---------------------------------------------------------------------------
 * 4. Same-day dispatch countdown on the product page
 * ------------------------------------------------------------------------ */

add_action( 'woocommerce_single_product_summary', function () {
	$tz  = new DateTimeZone( 'Europe/Bratislava' );
	$now = new DateTime( 'now', $tz );
	$dow = (int) $now->format( 'N' ); // 1 = Mon ... 7 = Sun

	$cutoff = ( clone $now )->setTime( LUMO_DISPATCH_CUTOFF, 0 );
	if ( $dow <= 5 && $now < $cutoff ) {
		$diff = $now->diff( $cutoff );
		$msg  = sprintf( 'Order within <strong>%dh %dm</strong> and we ship <strong>today</strong>.', $diff->h, $diff->i );
	} else {
		$next = ( clone $now )->modify( '+1 day' );
		while ( (int) $next->format( 'N' ) > 5 ) {
			$next->modify( '+1 day' );
		}
		$msg = sprintf( 'Order now and we ship on <strong>%s</strong>.', $next->format( 'l' ) );
	}
	echo '<p class="lumo-dispatch" style="background:#fff;border-left:4px solid #c8813a;padding:.7em 1em;border-radius:6px">&#128666; '
		. wp_kses_post( $msg ) . ' Delivery to Slovakia &amp; Czechia in 1&ndash;2 working days.</p>';
}, 25 );
