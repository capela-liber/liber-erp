/** @odoo-module **/
import { registry } from "@web/core/registry";

/* FECHAR UMA FEIRA QUE AINDA NÃO ACABOU (29/11/2026).
 *
 * O Retorno foi apertado no penúltimo dia da Feira da USP e levou a mesa, os
 * caixas e o acesso da equipe. O que se prova na tela: o botão é vermelho e
 * se chama Fechamento; antes do último dia ele não fecha, abre uma janela; a
 * janela não fecha sem motivo; desistir deixa a feira como estava.
 *
 * Rótulos em português: o usuário do tour nasce em pt_BR. */
registry.category("web_tour.tours").add("fair_early_closing_tour", {
    url: "/odoo/action-liber_fairs.action_event_fair",
    steps: () => [
        {
            trigger: ".o_data_row .o_data_cell:contains('Feira que Ainda Não Acabou')",
            content: "Abrir a feira em curso",
            run: "click",
        },
        {
            // Só existe o botão que pergunta: o que fecha direto fica
            // escondido enquanto faltar dia.
            trigger: ".o_form_view:not(:has(button[name='action_return'])) button[name='action_ask_early_closing'].btn-danger:contains('Fechamento')",
            content: "O Fechamento é vermelho, e antes do fim ele pergunta",
            run: "click",
        },
        {
            trigger: ".modal .alert-danger",
            content: "A janela avisa o que o fechamento faz",
        },
        {
            trigger: ".modal footer button[special='cancel']",
            content: "Desistir: a feira continua aberta",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='shipped']",
            content: "Nada mudou: continua Enviado",
        },
        {
            trigger: "button[name='action_ask_early_closing']",
            content: "Agora de verdade",
            run: "click",
        },
        {
            trigger: ".modal .o_field_widget[name='reason'] textarea",
            content: "O motivo é obrigatório",
            run: "edit Os organizadores encerraram o evento um dia antes.",
        },
        {
            trigger: ".modal footer button[name='action_confirm'].btn-danger",
            content: "Fechar a feira agora",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='returned']",
            content: "A feira fechou, com o motivo no histórico",
        },
    ],
});
