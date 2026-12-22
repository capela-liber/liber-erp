/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * The accounting administrator fetches the PTAX by hand (14/12/2026).
 *
 * The cron does this every weekend; the button is the fallback the Monday
 * warning points to. The tour proves the door for the profile that uses it:
 * the currency list opens, the "Fetch PTAX" button is there, and pressing it
 * records the rates (the BCB is simulated in tests/test_tour_ptax.py).
 *
 * Run it live from the browser console (developer mode, on `testing`):
 *     odoo.startTour("ptax_fetch_tour")
 */
registry.category("web_tour.tours").add("ptax_fetch_tour", {
    url: "/odoo/action-base.action_currency_form",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "The currency list opens for the accounting administrator",
        },
        {
            trigger: "button.o_ptax_fetch",
            content: "Fetch the PTAX from the Banco Central",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('PTAX rates recorded'):contains('EUR: 2')",
            content: "The two EUR business days were recorded",
        },
    ],
});
