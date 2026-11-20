/* global posmodel */
/**
 * Uma venda no balcão e o recibo que sai dela (19/11/2026).
 *
 * Abre o caixa, vende um livro, paga e valida. O recibo tem de trazer o
 * DANFE NFC-e -- chave, QR Code da SEFAZ, protocolo -- e não o QR do
 * autofaturamento do Odoo; e o rodapé é "Desenvolvido por Liber".
 *
 * A Focus é simulada no teste (tests/test_tour_recibo.py).
 */
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ReceiptScreen from "@point_of_sale/../tests/pos/tours/utils/receipt_screen_util";
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("liber_pos_nfce_recibo_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Livro do Recibo", "1"),
            ProductScreen.clickPayButton(),
            PaymentScreen.clickPaymentMethod("PIX do Recibo"),
            PaymentScreen.clickValidate(),
            ReceiptScreen.receiptIsThere(),
            {
                trigger: ".pos-receipt .liber-nfce:contains('DANFE NFC-e')",
                content: "O recibo é o cupom fiscal",
            },
            {
                trigger: ".pos-receipt .liber-nfce:contains('3526 1135 2880')",
                content: "Com a chave de acesso, em grupos de quatro",
            },
            {
                trigger: ".pos-receipt .liber-nfce img.liber-nfce-qrcode",
                content: "E o QR Code da SEFAZ",
            },
            {
                trigger: ".pos-receipt:not(:has(.pos-receipt-qr))",
                content: "Sem o QR do autofaturamento do Odoo",
            },
            {
                trigger: ".pos-receipt .footer-powered-by:contains('Liber')",
                content: "Desenvolvido por Liber",
            },
        ].flat(),
});
