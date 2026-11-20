/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Royalty Debts must list counter (PoS) sales: the test books one, then a
 * contracts user opens the report, drops the default grouping, applies
 * "Accrued at the PoS" and must find the counter's row.
 *
 * Live, from the console on Royalty Debts: odoo.startTour("pos_royalty_debts_tour")
 */
registry.category("web_tour.tours").add("pos_royalty_debts_tour", {
    steps: () => [
        {
            trigger: ".o_switch_view.o_list",
            content: "Switch Royalty Debts to the list",
            run: "click",
        },
        {
            trigger: ".o_searchview_facet:contains('Financial Account') .o_facet_remove",
            content: "Drop the default grouping",
            run: "click",
        },
        {
            trigger: ".o_searchview_dropdown_toggler",
            content: "Open the filters",
            run: "click",
        },
        {
            trigger: ".o-dropdown-item:contains('Accrued at the PoS')",
            content: "Only counter sales",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row:contains('-2.10')",
            content: "The counter sale is listed (3 copies x R$ 10 at 7% = R$ 2,10)",
        },
    ],
});
