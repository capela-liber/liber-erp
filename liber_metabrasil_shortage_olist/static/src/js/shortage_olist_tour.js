/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * The SAC opens an Olist order whose second package goes straight from the
 * printer, and sees it: the warning, the attached order and where it stands.
 * Seeded by tests/test_tour_shortage_olist.py, as an Olist operator.
 */
registry.category("web_tour.tours").add("liber_shortage_olist_tour", {
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row td:contains('900')",
            content: "The SAC opens the Olist order",
            run: "click",
        },
        {
            trigger: ".o_form_view .alert-warning:contains('segue em dropship')",
            content: "The SAC is told a second package comes from the printer",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='dropship_resumo']:contains('aguarda o comercial')",
            content: "The attached order and where it stands",
        },
        {
            trigger: ".o_form_view a.nav-link:contains('Itens')",
            content: "The SAC opens the items",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_list_renderer button.o_dropship_falta_enviar",
            content: "The truck marks the book that goes by dropship",
            run: "click",
        },
        {
            trigger: ".o_notification:contains('aguarda o comercial')",
            content: "The truck tells where the second package stands",
        },
    ],
});
