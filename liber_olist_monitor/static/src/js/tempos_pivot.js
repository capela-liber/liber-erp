/** @odoo-module **/

import { registry } from "@web/core/registry";
import { pivotView } from "@web/views/pivot/pivot_view";
import { PivotModel } from "@web/views/pivot/pivot_model";

/**
 * A tabela dos Tempos sem a medida "Total" do Odoo.
 *
 * Toda tabela dinâmica oferece a contagem de linhas ("Total", em português).
 * Nesta visão cada linha é um pedido, então ela repete, número por número, a
 * medida "Pedidos" — duas colunas iguais lado a lado (captura do dono,
 * 12/12/2026). Fica a que tem nome de gente.
 */
class TemposPivotModel extends PivotModel {
    async _loadData(config, prune) {
        const metaData = config.metaData;
        if (metaData.measures) {
            delete metaData.measures.__count;
        }
        // Favorito ou estado antigo pode trazer a contagem ligada.
        const ativas = (metaData.activeMeasures || []).filter((m) => m !== "__count");
        metaData.activeMeasures = ativas.length ? ativas : ["pedidos"];
        return super._loadData(config, prune);
    }
}

registry.category("views").add("olist_tempos_pivot", {
    ...pivotView,
    Model: TemposPivotModel,
});
