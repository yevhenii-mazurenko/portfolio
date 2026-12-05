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

/* ===========================================================================
 * Fixes from the UX / CRO audit (see AUDIT.md)
 * ======================================================================== */

/* ---------------------------------------------------------------------------
 * 5. [Audit #1] Coffee in the grid: "Choose grind" instead of a blind
 *    "Add to cart" that silently put whole beans in the cart.
 * ------------------------------------------------------------------------ */

add_filter( 'woocommerce_loop_add_to_cart_link', function ( $html, $product ) {
	if ( ! lumo_is_coffee( $product->get_id() ) || ! $product->is_in_stock() ) {
		return $html;
	}
	return sprintf(
		'<a href="%s" class="button lumo-choose-grind" aria-label="%s">Choose grind</a>',
		esc_url( $product->get_permalink() ),
		esc_attr( sprintf( 'Choose grind for %s', $product->get_name() ) )
	);
}, 10, 2 );

/* ---------------------------------------------------------------------------
 * 6. [Audit #2] Unit price for coffee (EU Directive 98/6/EC):
 *    "250 g · 5,16 € / 100 g" under every coffee price.
 * ------------------------------------------------------------------------ */

function lumo_unit_price_html( $product ) {
	if ( ! lumo_is_coffee( $product->get_id() ) ) {
		return '';
	}
	$grams = (float) $product->get_weight() * 1000; // net weight stored in kg
	$price = (float) wc_get_price_to_display( $product );
	if ( $grams <= 0 || $price <= 0 ) {
		return '';
	}
	return sprintf(
		'<span class="lumo-unit-price" style="display:block;font-size:.8em;color:#7a6a5c;font-weight:400">%d g &middot; %s / 100 g</span>',
		(int) $grams,
		wc_price( $price / $grams * 100 )
	);
}

add_filter( 'woocommerce_get_price_html', function ( $html, $product ) {
	return $html . lumo_unit_price_html( $product );
}, 20, 2 );

/* ---------------------------------------------------------------------------
 * 7. [Audit #3] Free-shipping helper in the cart: suggest products that
 *    close the gap ("Add Paper Filters and you're almost there").
 * ------------------------------------------------------------------------ */

add_action( 'woocommerce_before_cart_table', function () {
	if ( ! WC()->cart ) {
		return;
	}
	$left = LUMO_FREE_SHIPPING_FROM - (float) WC()->cart->get_displayed_subtotal();
	if ( $left <= 0 ) {
		return;
	}
	$in_cart = array_map( fn( $item ) => $item['product_id'], WC()->cart->get_cart() );
	$items   = wc_get_products( array( 'status' => 'publish', 'stock_status' => 'instock', 'limit' => -1, 'exclude' => $in_cart ) );

	// Products whose price is closest to the missing amount: small add-ons, not a 49 EUR grinder.
	usort( $items, fn( $a, $b ) => abs( (float) $a->get_price() - $left ) <=> abs( (float) $b->get_price() - $left ) );
	$items = array_slice( $items, 0, 3 );
	if ( ! $items ) {
		return;
	}
	echo '<div class="lumo-gap" style="margin:-.5em 0 1.5em"><strong>Complete your order:</strong><ul style="list-style:none;margin:.5em 0 0;display:flex;gap:.6em;flex-wrap:wrap">';
	foreach ( $items as $p ) {
		printf(
			'<li style="background:#fff;border-radius:10px;padding:.5em .8em"><a href="%s">%s</a> &ndash; %s</li>',
			esc_url( $p->get_permalink() ),
			esc_html( $p->get_name() ),
			wp_kses_post( wc_price( wc_get_price_to_display( $p ) ) )
		);
	}
	echo '</ul></div>';
} );

/* ---------------------------------------------------------------------------
 * 8. [Audit #4] Grind can be changed in the cart, not only on the product page.
 * ------------------------------------------------------------------------ */

// Printed after the product name (an action, so the <select> is not stripped by wp_kses).
add_action( 'woocommerce_after_cart_item_name', function ( $cart_item, $key ) {
	if ( empty( $cart_item['lumo_grind'] ) ) {
		return;
	}
	printf( '<br><label style="font-size:.85em">Grind: <select name="lumo_cart_grind[%s]" style="margin-top:.4em">', esc_attr( $key ) );
	foreach ( LUMO_GRINDS as $g => $label ) {
		printf( '<option value="%s"%s>%s</option>', esc_attr( $g ), selected( $g, $cart_item['lumo_grind'], false ), esc_html( $label ) );
	}
	echo '</select></label>';
}, 10, 2 );

add_filter( 'woocommerce_get_item_data', function ( $item_data, $cart_item ) {
	// On the cart page the editable select replaces the read-only "Grind" line.
	if ( is_cart() ) {
		$item_data = array_values( array_filter( $item_data, fn( $row ) => 'Grind' !== $row['key'] ) );
	}
	return $item_data;
}, 20, 2 );

add_action( 'woocommerce_update_cart_action_cart_updated', function ( $updated ) {
	$posted = wp_unslash( $_POST['lumo_cart_grind'] ?? array() ); // phpcs:ignore WordPress.Security.NonceVerification -- WC verifies the cart nonce before this hook
	foreach ( (array) $posted as $key => $grind ) {
		$grind = sanitize_key( $grind );
		if ( isset( WC()->cart->cart_contents[ $key ] ) && array_key_exists( $grind, LUMO_GRINDS ) ) {
			WC()->cart->cart_contents[ $key ]['lumo_grind'] = $grind;
			$updated = true;
		}
	}
	WC()->cart->set_session();
	return $updated;
} );
