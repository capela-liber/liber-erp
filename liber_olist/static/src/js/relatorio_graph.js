/** @odoo-module **/

import { registry } from "@web/core/registry";
import { graphView } from "@web/views/graph/graph_view";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { pivotView } from "@web/views/pivot/pivot_view";
import { _t } from "@web/core/l10n/translation";

/**
 * A contagem do Odoo ("Count", que o pt_BR traduz "Total") conta LINHAS do
 * pedido: cada livro de cada pedido -- nem exemplares (isso é a Qtd) nem
 * pedidos. Ao lado de "Total pago" o "Total" confundia (dono, 19/12/2026).
 *
 * O nome vem de `fieldAttrs.__count.string`, que o Odoo lê do arch; mas a
 * validação de view em Python recusa `<field name="__count"/>` ("o campo não
 * existe"). Então o nome entra aqui, depois do parser, no gráfico e no pivô.
 */
const NOME_DA_CONTAGEM = _t("Nº de itens");

function comContagemNomeada(ArchParser) {
    return class extends ArchParser {
        parse(...args) {
            const archInfo = super.parse(...args);
            archInfo.fieldAttrs.__count = {
                ...(archInfo.fieldAttrs.__count || {}),
                string: NOME_DA_CONTAGEM,
            };
            return archInfo;
        }
    };
}

/**
 * O gráfico do Relatório, que abre a lista JÁ COM as outras visões
 * (11/11/2026).
 *
 * O clique na barra do Odoo abre o recorte só com lista e formulário — sem
 * os botões de troca de visão no canto. O dono quer olhar o mesmo recorte
 * (aquele dia, aquele canal) em gráfico e pivô sem voltar pela trilha.
 * Basta a ação aberta levar as visões do Relatório junto: lista primeiro,
 * que é o que o clique pediu; gráfico e pivô no seletor.
 */
export class OlistRelatorioGraphRenderer extends GraphRenderer {
    openView(domain, views, context, newWindow) {
        const ids = {};
        for (const [viewId, viewType] of this.env.config.views || []) {
            ids[viewType] = viewId;
        }
        const porTipo = Object.fromEntries(views.map((v) => [v[1], v]));
        const completas = ["list", "graph", "pivot", "form"].map(
            (tipo) => porTipo[tipo] || [ids[tipo] || false, tipo]
        );
        return super.openView(domain, completas, context, newWindow);
    }
}

registry.category("views").add("olist_relatorio_graph", {
    ...graphView,
    ArchParser: comContagemNomeada(graphView.ArchParser),
    Renderer: OlistRelatorioGraphRenderer,
});

registry.category("views").add("olist_relatorio_pivot", {
    ...pivotView,
    ArchParser: comContagemNomeada(pivotView.ArchParser),
});
