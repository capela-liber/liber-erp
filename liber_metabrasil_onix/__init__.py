# -*- coding: utf-8 -*-
from . import models
from . import wizards


def post_init_hook(env):
    """Fit the files the house already has, where there is no doubt."""
    env['product.template'].sudo().search([
        ('metabooks_product_type.name', '=', 'pbook'),
    ])._metabrasil_autofill_files()
