import json
import requests

from odoo import models, fields
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Logistics information
    logistics_status = fields.Selection(
        [
            ('not_sent', 'Not Sent'),
            ('sent', 'Sent'),
        ],
        string='Logistics Status',
        default='not_sent',
        copy=False,
        readonly=True,
    )

    logistics_order_id = fields.Char(
        string='Logistics Order ID',
        readonly=True,
        copy=False,
    )

    tracking_number = fields.Char(
        string='Tracking Number',
        readonly=True,
        copy=False,
    )

    logistics_response = fields.Text(
        string='API Response',
        readonly=True,
        copy=False,
    )

    def action_send_to_logistics(self):
        """Send the current Sales Order to Logistics API."""

        self.ensure_one()

        # 1. Check the Sales Order state
        if self.state not in ('sale', 'done'):
            raise UserError(
                'Please confirm the Sales Order before sending it to Logistics.'
            )

        # 2. Prevent sending the same order twice
        if self.logistics_status == 'sent':
            raise UserError(
                'This Sales Order has already been sent to Logistics.'
            )

        # 3. Get API settings
        config = self.env['ir.config_parameter'].sudo()

        api_url = config.get_param(
            'logistics_integration.api_url'
        )

        api_token = config.get_param(
            'logistics_integration.api_token'
        )

        if not api_url:
            raise UserError(
                'Please configure the Logistics API URL first.'
            )

        # 4. Get customer and delivery information
        customer = self.partner_id
        shipping = self.partner_shipping_id or customer

        # 5. Prepare order products
        order_items = []

        for line in self.order_line:
            if line.product_id and not line.display_type:
                order_items.append({
                    'product': line.product_id.display_name,
                    'quantity': line.product_uom_qty,
                    'unit_price': line.price_unit,
                    'subtotal': line.price_subtotal,
                })

        # 6. Prepare JSON payload
        payload = {
            'order_reference': self.name,

            'customer': {
                'name': customer.name,
                'phone': customer.phone or '',
                'email': customer.email or '',
            },

            'delivery_address': {
                'name': shipping.name or '',
                'street': shipping.street or '',
                'street2': shipping.street2 or '',
                'city': shipping.city or '',
                'zip': shipping.zip or '',
                'country': shipping.country_id.name or '',
            },

            'items': order_items,

            'total_amount': self.amount_total,

            'currency': self.currency_id.name,
        }

        # 7. Prepare request headers
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }

        if api_token:
            headers['Authorization'] = f'Bearer {api_token}'

        # 8. Send request to Logistics API
        try:
            response = requests.post(
                api_url,
                json=payload,
                headers=headers,
                timeout=30,
            )

            response.raise_for_status()

            # 9. Read API response
            try:
                result = response.json()
            except ValueError:
                raise UserError(
                    'Logistics API returned an invalid JSON response.'
                )

            # 10. Save returned information
            self.write({
                'logistics_status': 'sent',
                'logistics_order_id': str(
                    result.get('shipment_id') or
                    result.get('order_id') or ''
                ),
                'tracking_number': result.get(
                    'tracking_number', ''
                ),
                'logistics_response': json.dumps(
                    result,
                    indent=4,
                    ensure_ascii=False,
                ),
            })

            # 11. Show success message
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Logistics Integration',
                    'message': 'Order sent successfully!',
                    'type': 'success',
                    'sticky': False,
                },
            }

        except requests.exceptions.Timeout:
            raise UserError(
                'Logistics API request timed out. Please try again.'
            )

        except requests.exceptions.RequestException as error:
            raise UserError(
                f'Failed to connect to Logistics API:\n{str(error)}'
            )
