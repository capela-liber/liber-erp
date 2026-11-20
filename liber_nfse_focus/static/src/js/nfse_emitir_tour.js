/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * The financial assistant issues a service invoice (NFS-e) (13/11/2026).
 *
 * Starts on the posted service invoice (the test passes its URL), clicks
 * "Emitir NFS-e", then "Consultar prefeitura", and reads the green ribbon.
 * The Focus is faked in tests/test_tour_nfse.py; nothing leaves the machine.
 * Buttons are matched by name, not by text: the label is translated.
 */
registry.category("web_tour.tours").add("nfse_emitir_tour", {
    steps: () => [
        {
            trigger: ".o_form_view_container .o_form_statusbar",
            content: "The service invoice opens for the financial assistant",
        },
        {
            trigger: ".o_form_view_container .o_notebook .nav-link:contains('NFS-e')",
            content: "The NFS-e tab is there",
        },
        {
            trigger: "button[name='action_nfse_emitir']",
            content: "Issue the service invoice",
            run: "click",
        },
        {
            trigger: "button[name='action_nfse_consultar']",
            content: "It went out: now ask the city hall",
            run: "click",
        },
        {
            trigger: ".ribbon:contains('NFS-e autorizada')",
            content: "Authorized",
        },
        {
            trigger: "body:not(:has(button[name='action_nfse_emitir']))",
            content: "And it cannot be issued twice",
        },
    ],
});
