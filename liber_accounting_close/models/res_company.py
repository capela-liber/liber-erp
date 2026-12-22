from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    accountant_id = fields.Many2one(
        'res.partner', string="Accountant",
        help="Who receives the monthly package. A contact, and not just an "
             "address: the accounting office has a name, a tax number and a "
             "history of what was sent to it, and a package that goes to a "
             "loose string leaves none of that behind. One per company -- "
             "each has its own bookkeeping, and often its own accountant.")
    # Related só para a tela: quem escolhe o contato quer VER o endereço que
    # vai ser usado sem ter de abrir a ficha. Escolher um contato sem e-mail é
    # o erro fácil desta configuração, e é aqui que ele aparece.
    accountant_email = fields.Char(
        string="Accountant's e-mail", related='accountant_id.email',
        readonly=True)
    close_include_attachments = fields.Boolean(
        string="Include the bills' documents",
        default=False,
        help="Put every file attached to the month's bills inside the "
             "package -- invoice, slip and payment receipt. Off by default: "
             "an accountant who only checks the figures does not need them, "
             "and they take the package from one megabyte to thirty, which "
             "is more than e-mail carries.")
