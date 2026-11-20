# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class EdlabContract(models.Model):
    _inherit = "edlab.contract"

    edlab_license_invoice_ids = fields.One2many(
        "account.move",
        "edlab_license_contract_id",
        string="Licensing Invoices",
    )
    edlab_license_count = fields.Integer(
        string="Licensing",
        compute="_compute_edlab_license_count",
    )

    @api.depends("edlab_license_invoice_ids")
    def _compute_edlab_license_count(self):
        Move = self.env["account.move"].sudo()
        for contract in self:
            contract.edlab_license_count = Move.search_count([
                ("edlab_license_contract_id", "=", contract.id),
                ("move_type", "in", ("out_invoice", "out_refund")),
                ("state", "!=", "cancel"),
            ]) if isinstance(contract.id, int) else 0

    def action_view_license_invoices(self):
        """The contract's licensing invoices, and where new ones are made.

        No wizard: the list's own *New* button is the way in. The context only
        names the contract; the invoice's defaults (journal of the contract's
        company, licensing product, account and the beneficiaries' analytic
        accounts) come from ``account.move.default_get``. Putting them in the
        context instead would leak ``default_journal_id`` into every popup
        opened from the invoice -- the payment wizard first of all."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Licensing - %s", self.name),
            "res_model": "account.move",
            "domain": [
                ("edlab_license_contract_id", "=", self.id),
                ("move_type", "in", ("out_invoice", "out_refund")),
            ],
            "views": [
                (self.env.ref("account.view_out_invoice_tree").id, "list"),
                (self.env.ref("account.view_move_form").id, "form"),
            ],
            "context": {
                "default_move_type": "out_invoice",
                "default_edlab_license_contract_id": self.id,
                # Shows "Locate licences made outside the module" in the
                # list's cog menu (static/src/js/locate_cog_menu.js).
                "edlab_license_can_locate": self._edlab_can_link_licences(),
            },
        }

    def _edlab_license_line_commands(self):
        """Default lines of a new licensing invoice: one per WORK.

        Each line names every beneficiary of that work (their analytic
        accounts at 100%): a licence of the work is one amount, and each
        beneficiary takes their own licensing % of all of it. Two heirs at
        20% each on a R$ 1.000 licence are owed R$ 200 apiece -- splitting
        the line between them would halve what each one is owed.

        Only the product and the work are set here; the income account and
        the analytic distribution follow from them in the line's computes
        (see account_move_line.py), so they survive a form that does not
        show the analytic column."""
        self.ensure_one()
        product = self.company_id._contract_license_product()
        commands = []
        works = self.royalty_line_ids.filtered("analytic_account_id").product_id
        for work in works:
            vals = {
                "name": _("Licensing of %(work)s (contract %(contract)s)",
                          work=work.display_name, contract=self.name),
                "quantity": 1.0,
                "edlab_license_work_id": work.id,
            }
            if product:
                vals["product_id"] = product.id
            commands.append((0, 0, vals))
        return commands

    # ------------------------------------------------------------------
    # Licences made OUTSIDE the module: locate and link them
    # ------------------------------------------------------------------
    def _edlab_can_link_licences(self):
        user = self.env.user
        return bool(self.env.su or (
            user.has_group("liber_copyright_contracts.group_contract_manager")
            and user.has_group("account.group_account_invoice")))

    def _edlab_check_can_link_licences(self):
        """Linking an invoice to a contract makes the author owed a share of
        it: a contract manager's call, and one that needs to SEE invoices
        that belong to no contract -- which only Invoicing rights do (contract
        users are fenced to the moves born from a contract)."""
        user = self.env.user
        if self.env.su:
            return
        if not user.has_group("liber_copyright_contracts.group_contract_manager"):
            raise AccessError(_(
                "Only Copyright Contract managers can link invoices to a "
                "contract."))
        if not user.has_group("account.group_account_invoice"):
            raise UserError(_(
                "Locating licences needs Invoicing rights: without them only "
                "the invoices already linked to a contract are visible."))

    def _edlab_unlinked_licence_domain(self):
        """Customer invoices of the contract's company that belong to no
        contract and sell no physical goods (a book sale is not a licence)."""
        self.ensure_one()
        return [
            ("move_type", "=", "out_invoice"),
            ("state", "in", ("draft", "posted")),
            ("company_id", "=", self.company_id.id),
            ("edlab_license_contract_id", "=", False),
            ("invoice_line_ids", "not any", [("product_id.type", "=", "consu")]),
        ]

    def action_locate_license_invoices(self):
        """The "Locate" button: invoices made outside the module, to link."""
        self.ensure_one()
        self._edlab_check_can_link_licences()
        return {
            "type": "ir.actions.act_window",
            "name": _("Locate licences - %s", self.name),
            "res_model": "account.move",
            "domain": self._edlab_unlinked_licence_domain(),
            "views": [
                (self.env.ref(
                    "liber_copyright_contracts_licensing.view_move_list_license_locate").id,
                 "list"),
                (self.env.ref("account.view_move_form").id, "form"),
            ],
            "context": {
                "create": False,
                "edlab_license_link_contract_id": self.id,
            },
        }

    def _edlab_link_licence_lines(self, work_by_line):
        """Make these invoice lines licences of this contract.

        ``work_by_line`` maps each product line to the work it licensed.
        On every invoice: the contract on the header; on each line the work
        and the beneficiaries' analytic accounts (added to whatever was
        there). The description and the income account are NOT touched: the
        invoice was already issued, and the licensee has it as it is. A paid
        invoice books the authors' shares right away, as the payment hook
        does for licences born in the module."""
        self.ensure_one()
        self._edlab_check_can_link_licences()
        moves = self.env["account.move"].sudo().browse()
        for line in work_by_line:
            moves |= line.move_id
        for move in moves:
            if move.edlab_license_contract_id and move.edlab_license_contract_id != self:
                raise UserError(_(
                    "Invoice %(move)s already licenses contract %(contract)s.",
                    move=move.name, contract=move.edlab_license_contract_id.name))
            if move.move_type != "out_invoice":
                raise UserError(_("Only customer invoices can be licences (%s).",
                                  move.name))
            goods = move.invoice_line_ids.filtered(
                lambda l: l.product_id.type == "consu")
            if goods:
                raise UserError(_(
                    "Invoice %(move)s sells goods (%(products)s): a book sale "
                    "is not a licence.", move=move.name,
                    products=", ".join(goods.product_id.mapped("display_name"))))
        works = self.royalty_line_ids.filtered("analytic_account_id").product_id
        for line, work in work_by_line.items():
            if work not in works:
                raise UserError(_(
                    "%(work)s is not a work of contract %(contract)s with an "
                    "analytic account.", work=work.display_name,
                    contract=self.name))
        # Keep what the issued invoice already says before the computes run.
        kept = {line: (line.name, dict(line.analytic_distribution or {}))
                for line in work_by_line}
        moves.write({"edlab_license_contract_id": self.id})
        for line, work in work_by_line.items():
            name, distribution = kept[line]
            accounts = self.royalty_line_ids.filtered(
                lambda r: r.product_id == work and r.analytic_account_id
            ).analytic_account_id
            distribution.update({str(a.id): 100.0 for a in accounts})
            line.sudo().write({
                "edlab_license_work_id": work.id,
                "name": name,
                "analytic_distribution": distribution,
            })
        paid = moves.filtered(lambda m: m.state == "posted"
                              and m.payment_state in ("paid", "in_payment"))
        created = 0
        if paid:
            created, _removed = self.royalty_line_ids.sudo()._edlab_sync_license_accruals(
                paid.invoice_line_ids)
        for move in moves:
            move.message_post(body=_(
                "Linked as a licence of contract %s.", self.name))
        self.message_post(body=_(
            "%(n)s invoice(s) made outside the module linked as licences: "
            "%(moves)s.", n=len(moves), moves=", ".join(moves.mapped("name"))))
        return created
