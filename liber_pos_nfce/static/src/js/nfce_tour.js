/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * O cupom que não saiu, reemitido pela tela (19/11/2026).
 *
 * Quem opera o balcão abre um pedido pago cuja NFC-e falhou (a rede da feira
 * caiu), aperta "Emitir NFC-e" e vê o cupom autorizado na aba NFC-e. O teste
 * de ORM prova a emissão; este prova que o perfil do PDV chega ao botão, que o
 * botão está no cabeçalho e que a aba renderiza.
 *
 * Ao vivo, no console (modo desenvolvedor):
 *     odoo.startTour("liber_pos_nfce_reemitir_tour")
 */
registry.category("web_tour.tours").add("liber_pos_nfce_reemitir_tour", {
    steps: () => [
        {
            trigger: ".o_form_view .o_form_statusbar button[name='action_nfce_emitir']",
            content: "O pedido pago com cupom em falha oferece a reemissão",
            run: "click",
        },
        {
            trigger: ".o_notebook .nav-link:contains('NFC-e')",
            content: "Abrir a aba do cupom",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name='nfce_status']:contains('Autorizada')",
            content: "O cupom voltou autorizado",
        },
        {
            trigger: ".o_field_widget[name='nfce_chave']:contains('3526')",
            content: "E com a chave de acesso",
        },
        {
            trigger: ".o_form_statusbar button[name='action_nfce_abrir_danfe']",
            content: "O DANFC-e ficou à mão",
        },
    ],
});
