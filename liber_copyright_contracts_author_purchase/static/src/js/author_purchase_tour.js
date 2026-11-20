/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Compra de autor, como COMERCIAL com Faturamento (não admin, sem o app de
 * contratos): uma fatura de cliente comum para o autor; confirmada, no
 * "Pagar" escolhe-se o diário "Pago com direito autoral" -- é o pagamento
 * que a faz compra de autor. Prova o que o ORM não vê: o diário oferecido a
 * esse perfil e o pagamento passando pela tela.
 */
registry.category("web_tour.tours").add("copyright_author_purchase_tour", {
    steps: () => [
        {
            trigger: ".o_form_view div[name='partner_id'] input",
            content: "The customer is the author",
            run: "edit Patativa",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Patativa do Assaré')",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='invoice_line_ids'] .o_field_x2many_list_row_add a:contains('Add a line')",
            content: "Add a line",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='invoice_line_ids'] .o_selected_row div[name='product_id'] input",
            run: "edit Cante lá",
        },
        {
            trigger: ".o-autocomplete--dropdown-item a:contains('Cante lá que eu canto cá')",
            run: "click",
        },
        {
            // O desconto de autor vem da lista, sozinho. Em edição, o 50 está
            // no VALOR da caixa, não no texto da célula.
            trigger: ".o_form_view div[name='invoice_line_ids'] .o_data_row:first td[name='discount'] input:value('50.00'), .o_form_view div[name='invoice_line_ids'] .o_data_row:first td[name='discount']:contains('50.00')",
            content: "The author's own work at 50%, by default",
        },
        {
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_form_saved",
        },
        {
            trigger: ".o_form_view button[name='action_post']",
            content: "Confirm",
            run: "click",
        },
        {
            trigger: ".o_form_view button[name='action_register_payment']",
            content: "Register payment",
            run: "click",
        },
        {
            trigger: ".modal div[name='journal_id'] input",
            content: "Pay with royalties",
            run: "edit Paid with",
        },
        {
            trigger: ".o-autocomplete--dropdown-item a:contains('Paid with royalties')",
            run: "click",
        },
        {
            trigger: ".modal div[name='journal_id'] input:value('Paid with royalties')",
        },
        {
            trigger: ".modal button[name='action_create_payments']",
            content: "Create payment",
            run: "click",
        },
        {
            trigger: ".o_form_view .ribbon:contains('Paid'), .o_form_view .ribbon:contains('In Payment')",
            content: "Paid with royalties",
        },
    ],
});
