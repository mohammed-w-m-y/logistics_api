
{
    'name': 'Logistics Integration',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': 'Integrate Odoo Sales Orders with Logistics API',
    'description': """
        Logistics Integration Module
        -----------------------------
        Send Sales Orders to external Logistics API.
        Receive shipment information and tracking numbers.
    """,
    'author': 'Your Name',
    'depends': [
        'sale',
        'stock',
    ],
    'data': [
        'views/sale_order_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
