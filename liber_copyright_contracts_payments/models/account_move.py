# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    edlab_contract_id = fields.Many2one(
        "edlab.contract",
        string="Copyright Contract",
        index=True,
        ondelete="set null",
        copy=False,
        help="Copyright contract this royalty payment bill was generated from.",
    )

    def _compute_amount(self):
        """When a royalty bill becomes paid, settle the royalties it pays.

        ``payment_state`` is a stored field computed here, so this is where the
        bill *becomes* paid. But the settlement itself (stamping the payment
        date, booking the compensating analytic entry) must NOT run inside the
        compute: it writes, creates and searches, and doing that in the middle
        of a recompute invalidates the cache of the very bill being computed.
        Registering a payment from the wizard died exactly like that -- the
        core was halfway through ``_compute_needed_terms`` (a bill without
        payment terms reads ``amount_total_signed`` there), the settlement ran,
        and ``needed_terms`` came back as ``False``:

            TypeError: 'bool' object does not support item assignment

        So the compute only NOTES which bills became paid, and the settlement
        runs in a ``precommit``: same transaction (it fails with the payment,
        never half of it), but after the ORM is done with the bill.
        """
        super()._compute_amount()
        paid = self.filtered(lambda m: isinstance(m.id, int)
                             and m._edlab_settles_royalties())
        if not paid:
            return
        precommit = self.env.cr.precommit
        pending = precommit.data.setdefault("edlab.royalty_bills_paid", set())
        if not pending:
            env = self.env

            def settle():
                ids = precommit.data.pop("edlab.royalty_bills_paid", set())
                env["account.move"].sudo().browse(ids).exists()\
                    ._edlab_settle_paid_royalties()

            precommit.add(settle)
        pending.update(paid.ids)

    def _edlab_settles_royalties(self):
        """A royalty bill that, as it stands, has paid its beneficiary.

        A DRAFT bill has not paid anybody. It matters that this is checked: a
        move that is still being built computes payment_state as "paid"
        (nothing due yet = nothing owed), so without this guard the mere act
        of generating the bill stamped a payment date on the royalty line --
        and the cutoff would then settle royalties nobody paid."""
        self.ensure_one()
        return (self.move_type == "in_invoice"
                and self.state == "posted"
                and self.payment_state in ("paid", "in_payment"))

    def _edlab_settle_paid_royalties(self):
        """For every royalty line these paid bills pay, stamp the day the bill
        was generated as the last payment date and book the settlement on its analytic account (a
        positive compensating entry that clears the open royalties up to that
        date), so the payment shows right away, without waiting for a manual
        "Fill Royalty Lines" run. Re-checks the state: between the compute and
        the commit the payment may have been undone."""
        for move in self:
            if not move._edlab_settles_royalties():
                continue
            # The cutoff is the day the bill was GENERATED, when its amounts
            # were read from the analytic accounts -- not the day it was paid.
            # Sales booked between the two were not in the bill; stamping the
            # payment day settled them without paying them (a bill
            # of 30/11 paid on 08/12). Not invoice_date: it can be edited.
            settled_until = fields.Date.context_today(
                move, move.create_date or fields.Datetime.now())
            royalty_lines = move.line_ids.mapped("edlab_royalty_line_id")
            to_update = royalty_lines.filtered(
                lambda r: not r.last_payment_date
                or r.last_payment_date < settled_until
            )
            if to_update:
                to_update.sudo().write({"last_payment_date": settled_until})
                # Empty invoices: only the last-payment-date cutoff runs, which
                # books the positive settlement that clears the open royalties.
                to_update.sudo()._book_royalties_from_invoices(
                    self.env["account.move"]
                )
