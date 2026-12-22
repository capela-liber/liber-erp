/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * B2C opens an Olist order whose backorder was cancelled by hand in Odoo,
 * sees the red warning and dismisses it on the Olist side.
 * Seeded by tests/test_tour_cancel_alert_olist.py, as an Olist operator.
 */
registry.category("web_tour.tours").add("liber_cancel_alert_olist_tour", {
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td:contains('777')",
            content: "B2C opens the Olist order",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_envio_cancelado:contains('Livro do Aviso')",
            content: "B2C sees what will not ship",
        },
        {
            trigger: ".o_form_view .o_envio_cancelado button[name='action_dispensar_envio_cancelado']",
            content: "B2C dismisses the warning on the Olist side",
            run: "click",
        },
        {
            trigger: ".o-mail-Message:contains('dispensado')",
            content: "The dismissal stays in the history",
        },
    ],
});
