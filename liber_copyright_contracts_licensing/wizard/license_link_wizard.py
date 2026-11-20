# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EdlabLicenseLinkWizard(models.TransientModel):
    """Which work did each line of these invoices license?

    Opened from the contract's "Locate" list with the invoices picked there.
    One row per product line; a single-work contract comes filled."""
    _name = "edlab.license.link.wizard"
    _description = "Link licences made outside the module"

    contract_id = fields.Many2one("edlab.contract", required=True, readonly=True)
    work_ids = fields.Many2many(
        "product.template", compute="_compute_work_ids",
        string="Works of the contract")
    line_ids = fields.One2many(
        "edlab.license.link.wizard.line", "wizard_id", string="Lines")

    @api.depends("contract_id")
    def _compute_work_ids(self):
        for wizard in self:
            wizard.work_ids = wizard.contract_id.royalty_line_ids.filtered(
                "analytic_account_id").product_id

    @api.model
    def _edlab_open(self, contract, moves):
        works = contract.royalty_line_ids.filtered("analytic_account_id").product_id
        if not works:
            raise UserError(_(
                "Contract %s has no beneficiary with an analytic account yet: "
                "create the analytic accounts first.", contract.name))
        lines = moves.invoice_line_ids.filtered(lambda l: l.display_type == "product")
        if not lines:
            raise UserError(_("The selected invoices have no product line."))
        wizard = self.create({
            "contract_id": contract.id,
            "line_ids": [(0, 0, {
                "move_line_id": line.id,
                "work_id": works.id if len(works) == 1 else False,
            }) for line in lines],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Link to contract %s", contract.name),
            "res_model": self._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_link(self):
        self.ensure_one()
        missing = self.line_ids.filtered(lambda l: not l.work_id)
        if missing:
            raise UserError(_(
                "Choose the licensed work on every line (%s left).", len(missing)))
        created = self.contract_id._edlab_link_licence_lines(
            {line.move_line_id: line.work_id for line in self.line_ids})
        moves = self.line_ids.move_line_id.move_id
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Licences linked"),
                "message": _(
                    "%(n)s invoice(s) linked to contract %(contract)s; "
                    "%(shares)s author share(s) booked from the paid ones.",
                    n=len(moves), contract=self.contract_id.name, shares=created),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class EdlabLicenseLinkWizardLine(models.TransientModel):
    _name = "edlab.license.link.wizard.line"
    _description = "Line to link as a licence"

    wizard_id = fields.Many2one("edlab.license.link.wizard", required=True,
                                ondelete="cascade")
    move_line_id = fields.Many2one("account.move.line", required=True,
                                   readonly=True, string="Invoice Line")
    move_id = fields.Many2one(related="move_line_id.move_id", string="Invoice")
    partner_id = fields.Many2one(related="move_line_id.move_id.partner_id",
                                 string="Licensee")
    name = fields.Char(related="move_line_id.name", string="Description")
    price_subtotal = fields.Monetary(related="move_line_id.price_subtotal")
    currency_id = fields.Many2one(related="move_line_id.currency_id")
    work_id = fields.Many2one(
        "product.template", string="Licensed Work",
        domain="[('id', 'in', parent.work_ids)]")
