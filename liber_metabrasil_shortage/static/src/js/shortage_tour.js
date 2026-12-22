/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * The depot refuses a shortage: open the delivery, refuse, and see the
 * shortage order come back as a smart button. Seeded by
 * tests/test_tour_shortage.py, run as a user with Inventory rights only.
 */
registry.category("web_tour.tours").add("liber_shortage_tour", {
    steps: () => [
        {
            trigger: ".o_form_view button[name='action_refuse_shortage']",
            content: "The delivery offers to dropship its shortage",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row td[name='qty_refuse']",
            content: "The missing quantity comes prefilled",
        },
        {
            trigger: ".modal button[name='action_confirm']",
            content: "Send to sales as dropship",
            run: "click",
        },
        {
            trigger: "body:not(:has(.modal)) .o_form_view button[name='action_view_shortage_sales']",
            content: "The shortage order shows on the delivery",
        },
    ],
});
