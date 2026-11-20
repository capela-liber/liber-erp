/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Legal has full access to Sign (18/11/2026).
 *
 * Logs in as the legal assistant, opens the Sign templates, opens one in the
 * form, then opens Sign > Settings > Roles, which only the Sign administrator
 * reaches. Run live (developer mode): odoo.startTour("liber_juridico_sign_tour")
 * or headless from tests/test_tour_juridico_sign.py.
 */
registry.category("web_tour.tours").add("liber_juridico_sign_tour", {
    url: "/odoo/action-sign_oca.sign_oca_template_act_window",
    steps: () => [
        {
            trigger: ".o_kanban_record:contains('Contrato do Tour')",
            content: "The Sign templates open for the legal profile",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='name']",
            content: "The template opens in the form",
        },
        {
            trigger: ".o_main_navbar .o_menu_sections :contains('Settings')",
            content: "Sign settings are there: legal is the Sign administrator",
            run: "click",
        },
        {
            trigger: ".o-dropdown--menu .o-dropdown-item:contains('Roles')",
            content: "Open the signing roles",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row",
            content: "The roles list opens",
        },
    ],
});
