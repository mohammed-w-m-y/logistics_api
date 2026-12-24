{
    'name': 'Logistics Integration',
    'version': '19.0.1.0.3',
    'category': 'Inventory/Delivery',
    'summary': 'Integrate Odoo Delivery Orders with Logistics Shipping API',
    'description': """
        Logistics Integration Module
        -----------------------------
        Send delivery orders to an external Logistics API.
        Create shipments and receive tracking information.
        Support shipment cancellation, return shipments,
        shipping labels and tracking history.
        Independent Logistics workflow without carrier-specific
        shipping provider integration.
    """,
    'author': 'Mohamed',
    'depends': [
        'sale',
        'stock',
    ],
    'data': [
        'views/sale_order_views.xml',
    ],
    'external_dependencies': {
        'python': ['requests'],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
