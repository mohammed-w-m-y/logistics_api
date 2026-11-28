import json
import requests

from odoo import models, fields, api
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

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

    def _get_logistics_token(self, config):
        """Perform handshake/authentication if Auth URL is configured, else fallback to stored token."""
        auth_url = (config.get_param('logistics_integration.auth_url') or '').strip()
        api_key_or_token = (config.get_param('logistics_integration.api_token') or '').strip()

        if not auth_url:
            return api_key_or_token

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        payload = {}
        if api_key_or_token:
            headers['X-API-Key'] = api_key_or_token
            payload['api_key'] = api_key_or_token

        try:
            response = requests.post(
                auth_url,
                json=payload,
                headers=headers,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json() if response.content else {}
            token = (
                    data.get('access_token')
                    or data.get('token')
                    or api_key_or_token
            )
            if not token:
                raise UserError('Handshake succeeded but no token was returned.')
            return token
        except ValueError:
            raise UserError('Logistics Auth endpoint returned invalid JSON.')
        except requests.exceptions.RequestException as error:
            raise UserError(f'Logistics handshake failed:\n{str(error)}')

    def action_send_to_logistics(self):
        """Send the current Outgoing Picking (Warehouse Out) to Logistics API."""
        self.ensure_one()

        if self.picking_type_code != 'outgoing':
            raise UserError(
                'Logistics API is only supported for Outgoing transfers (Warehouse Out).'
            )

        if self.logistics_status == 'sent':
            raise UserError(
                'This delivery has already been sent to Logistics.'
            )

        config = self.env['ir.config_parameter'].sudo()
        api_url = (config.get_param('logistics_integration.api_url') or '').strip()
        api_token = (self._get_logistics_token(config) or '').strip()

        if not api_url:
            raise UserError('Please configure the Logistics API URL first.')

        sale_order = self.sale_id
        customer = sale_order.partner_id if sale_order else self.partner_id
        shipping = self.partner_id

        order_items = []
        packages = []
        seen_package_ids = set()

        for move in self.move_ids:
            if move.product_id and move.product_uom_qty > 0:
                order_items.append({
                    'product': move.product_id.display_name,
                    'quantity': move.product_uom_qty,
                    'uom': move.product_uom.name or '',
                })

            for move_line in move.move_line_ids:
                pkg = move_line.result_package_id or move_line.package_id
                if pkg and pkg.id not in seen_package_ids:
                    seen_package_ids.add(pkg.id)
                    packages.append({
                        'package_name': pkg.name,
                        'package_type': pkg.package_type_id.name if pkg.package_type_id else '',
                    })

        sale_order = self.sale_id
        currency_name = (
            sale_order.currency_id.name
            if sale_order and sale_order.currency_id
            else (self.company_id.currency_id.name if self.company_id and self.company_id.currency_id else '')
        )

        payload = {
            'picking_reference': self.name,
            'picking_type': self.picking_type_id.name or '',
            'origin': self.origin or '',
            'sale_order_reference': sale_order.name if sale_order else '',
            'customer': {
                'name': customer.name or '',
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
            'packages': packages,
            'currency': currency_name,
        }

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        if api_token:
            headers['Authorization'] = f'Bearer {api_token}'

        try:
            response = requests.post(
                api_url,
                json=payload,
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()

            try:
                result = response.json()
            except ValueError:
                raise UserError(
                    'Logistics API returned an invalid JSON response.'
                )

            self.write({
                'logistics_status': 'sent',
                'logistics_order_id': str(
                    result.get('shipment_id')
                    or result.get('order_id')
                    or ''
                ),
                'tracking_number': result.get('tracking_number', ''),
                'logistics_response': json.dumps(
                    result,
                    indent=4,
                    ensure_ascii=False,
                ),
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Logistics Integration',
                    'message': 'Delivery sent successfully!',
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

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    logistics_api_url = fields.Char(
        string='Logistics API URL',
        config_parameter='logistics_integration.api_url',
    )
    logistics_api_token = fields.Char(
        string='Logistics API Token',
        config_parameter='logistics_integration.api_token',
    )

    logistics_auth_url = fields.Char(
        string='Logistics Auth URL',
        config_parameter='logistics_integration.auth_url',
    )

    def action_test_logistics_connection(self):
        """Test API URL and Token against the configured (or mock) endpoint."""
        self.ensure_one()
        api_url = (self.logistics_api_url or '').strip()
        api_token = (self.logistics_api_token or '').strip()

        if not api_url:
            raise UserError('Please enter the Logistics API URL first.')

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }
        if api_token:
            headers['Authorization'] = f'Bearer {api_token}'

        try:
            response = requests.get(
                api_url,
                headers=headers,
                timeout=15,
            )
            if response.status_code == 501:
                message = (
                    'Server is reachable (HTTP 501: GET not supported on this '
                    'endpoint; POST is used for shipments).'
                )
                msg_type = 'success'
            else:
                response.raise_for_status()
                message = f'Connection successful (HTTP {response.status_code}).'
                msg_type = 'success'
        except requests.exceptions.RequestException as error:
            message = f'Connection failed: {str(error)}'
            msg_type = 'warning'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Logistics Token / Connection Test',
                'message': message,
                'type': 'info' if msg_type == 'success' else 'warning',
                'sticky': True,
            },
        }
