import requests

from odoo import models, fields
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    logistics_api_url = fields.Char(
        string="Logistics API URL",
        config_parameter="logistics_integration.api_url",
    )

    logistics_api_token = fields.Char(
        string="Logistics API Token",
        config_parameter="logistics_integration.api_token",
    )

    logistics_auth_url = fields.Char(
        string="Logistics Auth URL",
        config_parameter="logistics_integration.auth_url",
    )

    logistics_shipping_api_url = fields.Char(
        string="Logistics Shipping API Base URL",
        config_parameter="logistics_integration.shipping_api_url",
        default="http://127.0.0.1:5000",
    )

    def action_test_logistics_connection(self):
        self.ensure_one()

        api_url = (self.logistics_api_url or "").strip()
        api_token = (self.logistics_api_token or "").strip()

        if not api_url:
            raise UserError(
                "Please enter the Logistics API URL first."
            )

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"

        try:
            response = requests.get(
                api_url,
                headers=headers,
                timeout=15,
            )

            if response.status_code == 501:
                message = (
                    "Server is reachable (HTTP 501: GET not supported "
                    "on this endpoint; POST is used for shipments)."
                )

            else:
                response.raise_for_status()

                message = (
                    f"Connection successful (HTTP "
                    f"{response.status_code})."
                )

        except requests.exceptions.RequestException as error:
            message = f"Connection failed: {str(error)}"

            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Logistics Connection Test",
                    "message": message,
                    "type": "warning",
                    "sticky": True,
                },
            }

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Logistics Connection Test",
                "message": message,
                "type": "success",
                "sticky": True,
            },
        }
