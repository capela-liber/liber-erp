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

/**
 * A digital-book invoice (the monthly Bookwire one) goes out as NF-e
 * (29/11/2026).
 *
 * Ebooks are `service` on the product only so the order opens no delivery;
 * for the tax document they are books. On 13/11 the form read the product
 * type as the tax nature, hid "Emitir NFe" and offered "Emitir NFS-e". This
 * tour only looks: the right button is there, the wrong one and its tab are
 * not. Nothing is issued.
 */
registry.category("web_tour.tours").add("nfse_livro_digital_tour", {
    steps: () => [
        {
            trigger: ".o_form_view_container .o_form_statusbar",
            content: "The ebook invoice opens for the financial assistant",
        },
        {
            trigger: "button[name='action_focus_emitir']",
            content: "It offers the NF-e, as it always did",
        },
        {
            trigger: ".o_form_view_container:not(:has(button[name='action_nfse_emitir']))",
            content: "And does not offer the NFS-e",
        },
        {
            trigger: ".o_form_view_container .o_notebook:not(:has(.nav-link:contains('NFS-e')))",
            content: "Nor the NFS-e tab",
        },
    ],
});
