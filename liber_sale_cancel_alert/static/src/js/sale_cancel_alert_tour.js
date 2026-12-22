/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * A salesperson opens an order whose backorder was cancelled by hand, sees
 * the red warning and dismisses it once the decision is taken.
 * Seeded by tests/test_tour_cancel_alert.py.
 */
registry.category("web_tour.tours").add("liber_sale_cancel_alert_tour", {
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td:contains('Leitora do Aviso')",
            content: "Sales opens the order",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_delivery_cancel_alert:contains('Livro do Aviso')",
            content: "Sales sees what will not ship",
        },
        {
            trigger: ".o_form_view .o_delivery_cancel_alert button[name='action_dismiss_delivery_cancel']",
            content: "Sales dismisses the warning",
            run: "click",
        },
        {
            trigger: ".o-mail-Message:contains('dismissed')",
            content: "The dismissal stays in the history",
        },
    ],
});
