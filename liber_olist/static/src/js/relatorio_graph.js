/** @odoo-module **/

import { registry } from "@web/core/registry";
import { graphView } from "@web/views/graph/graph_view";
import { GraphRenderer } from "@web/views/graph/graph_renderer";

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
    Renderer: OlistRelatorioGraphRenderer,
});
