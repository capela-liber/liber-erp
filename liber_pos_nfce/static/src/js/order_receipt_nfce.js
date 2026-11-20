/** @odoo-module **/
/**
 * O recibo do balcão vira o cupom fiscal (19/11/2026).
 *
 * O PDV espera a sincronização antes de mostrar o recibo, e a sincronização
 * é que emite a NFC-e: com internet, o pedido volta do servidor já com chave,
 * protocolo e a URL do QR Code da SEFAZ. O QR é desenhado aqui no navegador
 * (o mesmo gerador do núcleo), sem ida ao servidor.
 *
 * Sem internet o pedido fica na fila do PDV e o recibo diz que o cupom fiscal
 * está pendente: ele sai quando a venda sincronizar, e se reimprime pelo
 * pedido.
 */
import { patch } from "@web/core/utils/patch";
import { OrderReceipt } from "@point_of_sale/app/screens/receipt_screen/receipt/order_receipt";
import { generateQRCodeDataUrl } from "@point_of_sale/utils";

patch(OrderReceipt.prototype, {
    get nfceAtivo() {
        return Boolean(this.order.config.nfce_enabled);
    },
    get nfceAutorizada() {
        return this.order.nfce_status === "autorizado" && Boolean(this.order.nfce_chave);
    },
    get nfceQrCode() {
        return this.order.nfce_qrcode_url
            ? generateQRCodeDataUrl(this.order.nfce_qrcode_url)
            : false;
    },
    get nfceChaveFormatada() {
        return (this.order.nfce_chave || "").replace(/(\d{4})(?=\d)/g, "$1 ");
    },
    get nfceConsumidor() {
        const vat = this.order.partner_id?.vat;
        return vat ? `CONSUMIDOR CPF/CNPJ: ${vat}` : "CONSUMIDOR NÃO IDENTIFICADO";
    },
});
