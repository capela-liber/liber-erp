# -*- coding: utf-8 -*-
"""The ONIX file Meta Brasil reads: built from plain dicts, no Odoo inside.

Meta Brasil speaks ONIX 3 "with adaptations" (Marcio Paz, 16/12/2026): the
specification names some tags the ONIX 2.1 way (MeasureTypeCode,
NumberOfPages, Illustrations, CoverImageLink, MediaFileLink) and adds its own
(ContentPaperType, ProductFormFeature 09 with PAGINASPB / PAGINASCOR /
PublicarMarketPlace). Their sample XML had not arrived when this was written,
so:

* every tag name lives in TAGS below, and the structure in one function per
  block: matching the sample is an edit here, nowhere else;
* their ONIX is a custom subset (Marcio, Meta's IT, 17/12/2026): no
  DescriptiveDetail nor PublishingDetail -- every field right under
  <Product> -- and Title, PersonName and PublicationDate in place of
  TitleDetail/TitleElement, PersonNameInverted and PublishingDate;
* the flap (orelha) is NOT written: the specification's example came blank,
  and inventing a feature value would put a guess in front of the printer.
  FLAP_FEATURE_VALUE stays None until Meta Brasil says what it is.

The operation is the FILE NAME (ONIX_, UNAVAILABLE_, CANCELLED_), as the
specification says; the body of an unavailable or cancelled file carries
only who the product is.
"""
import re
import unicodedata
from datetime import datetime
from xml.etree import ElementTree as ET

OPERATIONS = {
    'metadata': 'ONIX',
    'unavailable': 'UNAVAILABLE',
    'cancel': 'CANCELLED',
}

# ONIX code list 1 (notification type): 03 = confirmed record, 05 = delete.
NOTIFICATION = {'metadata': '03', 'unavailable': '03', 'cancel': '05'}

TAGS = {
    'measure_type': 'MeasureTypeCode',
    'pages': 'NumberOfPages',
    'paper': 'ContentPaperType',
    'cover_link': 'CoverImageLink',
    'body_link': 'MediaFileLink',
}

# Measure codes of the specification: mm for the three sides, grams.
MEASURES = (
    ('height', '01', 'mm'),
    ('width', '02', 'mm'),
    ('thickness', '03', 'mm'),
    ('weight', '08', 'gr'),
)

# The closed list of body papers Meta Brasil accepts, as they spell it.
PAPERS = [
    ('couche_brilho_115', 'Couche Brilho 115g'),
    ('couche_brilho_150', 'Couche Brilho 150g'),
    ('couche_fosco_115', 'Couche Fosco 115g'),
    ('couche_fosco_150', 'Couche Fosco 150g'),
    ('offset_63', 'Offset 63g'),
    ('offset_75', 'Offset 75g'),
    ('offset_90', 'Offset 90g'),
    ('offset_120', 'Offset 120g'),
    ('offset_150', 'Offset 150g'),
    ('polen_80', 'Polen 80g'),
]
PAPER_LABEL = dict(PAPERS)

FEATURE_TYPE = '09'
FLAP_FEATURE_VALUE = None


def file_name(operation, day):
    """ONIX_20261216.xml: one file per operation per day. A second file of
    the same day overwrites the first at Meta Brasil, so the caller gathers
    the whole day into one."""
    return '%s_%s.xml' % (OPERATIONS[operation], day.strftime('%Y%m%d'))


def number(value):
    """Decimal point, no trailing zeros: 23.0 -> '23', 7.5 -> '7.5'."""
    text = ('%.2f' % float(value)).rstrip('0').rstrip('.')
    return text or '0'


def _sub(parent, tag, text=None):
    node = ET.SubElement(parent, tag)
    if text is not None:
        node.text = str(text)
    return node


def _feature(parent, value, description):
    node = _sub(parent, 'ProductFormFeature')
    _sub(node, 'ProductFormFeatureType', FEATURE_TYPE)
    _sub(node, 'ProductFormFeatureValue', value)
    _sub(node, 'ProductFormFeatureDescription', description)


def _identity(product, book, operation):
    _sub(product, 'RecordReference', book['isbn'])
    _sub(product, 'NotificationType', NOTIFICATION[operation])
    ident = _sub(product, 'ProductIdentifier')
    _sub(ident, 'ProductIDType', '15')  # ISBN-13
    _sub(ident, 'IDValue', book['isbn'])


def _features(product, book):
    _feature(product, 'PublicarMarketPlace',
             'S' if book['marketplace'] else 'N')
    color = book.get('color_pages') or 0
    if color:
        _feature(product, 'PAGINASPB', book['pages'] - color)
        _feature(product, 'PAGINASCOR', color)
    if FLAP_FEATURE_VALUE and book.get('flap_cm'):
        _feature(product, FLAP_FEATURE_VALUE, number(book['flap_cm']))


def _descriptive(product, book):
    # Meta Brasil's ONIX has no <DescriptiveDetail>: every field sits right
    # under <Product> (Marcio, Meta's IT, 17/12/2026).
    _sub(product, 'ProductComposition', '00')
    _sub(product, 'ProductForm', book.get('product_form') or 'BC')
    _features(product, book)
    for key, code, unit in MEASURES:
        measure = _sub(product, 'Measure')
        _sub(measure, TAGS['measure_type'], code)
        _sub(measure, 'Measurement', number(book[key]))
        _sub(measure, 'MeasureUnitCode', unit)
    title = _sub(product, 'Title')
    _sub(title, 'TitleType', '01')
    _sub(title, 'TitleText', book['title'])
    if book.get('subtitle'):
        _sub(title, 'Subtitle', book['subtitle'])
    for seq, (role, name) in enumerate(book.get('contributors') or (), 1):
        contributor = _sub(product, 'Contributor')
        _sub(contributor, 'SequenceNumber', seq)
        _sub(contributor, 'ContributorRole', role)
        _sub(contributor, 'PersonName', name)
    language = _sub(product, 'Language')
    _sub(language, 'LanguageRole', '01')
    _sub(language, 'LanguageCode', book.get('language') or 'por')
    _sub(product, TAGS['pages'], book['pages'])
    illustrations = _sub(product, 'Illustrations')
    _sub(illustrations, 'IllustrationType',
         '02' if book.get('color_pages') else '01')
    _sub(product, TAGS['paper'], PAPER_LABEL[book['paper']])


def _links(product, book):
    _sub(product, TAGS['cover_link'], '%s_CAPA.pdf' % book['isbn'])
    _sub(product, TAGS['body_link'], '%s_MIOLO.pdf' % book['isbn'])


def _publishing(product, book):
    # No <PublishingDetail> either: Publisher and PublicationDate go
    # straight under <Product>.
    publisher = _sub(product, 'Publisher')
    _sub(publisher, 'PublishingRole', '01')
    _sub(publisher, 'PublisherName', book.get('publisher') or '')
    if book.get('publication_date'):
        _sub(product, 'PublicationDate',
             book['publication_date'].strftime('%Y%m%d'))
    supply = _sub(_sub(product, 'ProductSupply'), 'SupplyDetail')
    price = _sub(supply, 'Price')
    _sub(price, 'PriceType', '02')  # consumer price including tax
    _sub(price, 'PriceAmount', number(book['price']))
    _sub(price, 'CurrencyCode', 'BRL')


def build(operation, books, sender, now=None):
    """The whole file, as UTF-8 bytes. `books` is a list of dicts (see
    product.template._metabrasil_onix_data); unavailable and cancelled
    files read only 'isbn' from them."""
    if operation not in OPERATIONS:
        raise ValueError(operation)
    now = now or datetime.now()
    root = ET.Element('ONIXMessage', release='3.0')
    header = _sub(root, 'Header')
    _sub(_sub(header, 'Sender'), 'SenderName', sender)
    _sub(header, 'SentDateTime', now.strftime('%Y%m%dT%H%M'))
    for book in books:
        product = _sub(root, 'Product')
        _identity(product, book, operation)
        if operation == 'metadata':
            _descriptive(product, book)
            _links(product, book)
            _publishing(product, book)
    ET.indent(root)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding='utf-8')


def paper_from_text(text):
    """The closed-list key for a free-text paper ("Pólen Soft 80",
    "offset 90g"), or False when it does not match exactly one entry."""
    plain = unicodedata.normalize('NFKD', text or '').encode(
        'ascii', 'ignore').decode().lower()
    grams = re.findall(r'(\d{2,3})', plain)
    gram = grams[0] if grams else None
    if 'polen' in plain:
        return 'polen_80' if gram in (None, '80') else False
    if 'offset' in plain or 'off-set' in plain:
        key = 'offset_%s' % gram
        return key if key in PAPER_LABEL else False
    if 'couche' in plain:
        finish = 'brilho' if 'brilh' in plain else (
            'fosco' if 'fosc' in plain else None)
        key = 'couche_%s_%s' % (finish, gram)
        return key if finish and key in PAPER_LABEL else False
    return False
