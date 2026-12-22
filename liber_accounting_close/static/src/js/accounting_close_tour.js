/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * O fechamento do mês pela tela, no perfil de quem fecha.
 *
 * O teste de ORM prova que a conferência acha o que tem de achar e que o ZIP
 * sai com as quatro planilhas dentro. Ele não prova que a pessoa CHEGA lá: o
 * menu mora sob Faturamento > Contabilidade > Fechamento, que é guardado por
 * um grupo do core, e a lista de conferências é uma one2many que nasce por
 * `create` durante o clique -- direito que o perfil de Faturamento precisa ter
 * sobre um modelo que ele nunca vê no menu.
 *
 * É exatamente a forma do Access Error que já mordeu esta casa duas vezes: o
 * ORM mede o que o teste pediu, a tela pede mais.
 *
 * O mundo é semeado por tests/test_tour_close.py.
 *
 *     odoo.startTour("accounting_close_tour")
 */
registry.category("web_tour.tours").add("accounting_close_tour", {
    // Direto na ação: o menu de apps é instável sob web_responsive, e o que
    // se quer provar aqui é o fechamento, não a navegação.
    url: "/odoo/action-liber_accounting_close.action_accounting_close",
    steps: () => [
        {
            trigger: ".o_list_view",
            content: "A lista de pacotes abre para quem fecha o mês",
        },
        {
            trigger: ".o_list_button_add",
            content: "Abrir um fechamento novo",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='company_id']",
            content: "O formulário abre já com a empresa e o mês passado",
        },
        {
            trigger: ".o_form_button_save",
            content: "Gravar antes de conferir",
            run: "click",
        },
        {
            trigger: "button.o_close_check",
            content: "Conferir o mês: é o primeiro ato, antes de empacotar",
            run: "click",
        },
        {
            // A prova do direito de create sobre liber.accounting.close.check:
            // sem ele o clique acima morre em Access Error e nenhuma linha
            // aparece aqui.
            trigger: ".o_field_widget[name='check_ids'] .o_data_row",
            content: "As conferências do mês aparecem na lista",
        },
        {
            trigger: "button.o_close_build",
            content: "Montar o pacote",
            run: "click",
        },
        {
            trigger: "a[name='package']",
            content: "A aba do pacote",
            run: "click",
        },
        {
            // O ZIP existe e tem nome: o campo binário só mostra o link de
            // download quando há conteúdo gravado.
            trigger: ".o_field_widget[name='package'] .o_form_uri, .o_field_widget[name='package'] a",
            content: "O pacote está lá, pronto para ir ao contador",
        },
    ],
});
