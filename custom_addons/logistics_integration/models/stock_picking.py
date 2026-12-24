import requests

from odoo import fields, models, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    # ---------------------------------------------------------
    # ORIGINAL SHIPMENT FIELDS
    # ---------------------------------------------------------

    logistics_shipment_id = fields.Char(
        string="Logistics Shipment ID",
        copy=False,
        readonly=True,
    )

    logistics_shipping_tracking_number = fields.Char(
        string="Logistics Shipping Tracking Number",
        copy=False,
        readonly=True,
    )

    logistics_shipping_status = fields.Char(
        string="Logistics Shipping Status",
        copy=False,
        readonly=True,
    )

    logistics_shipping_tracking_history = fields.Text(
        string="Logistics Shipping Tracking History",
        copy=False,
        readonly=True,
    )

    logistics_shipping_tracking_url = fields.Char(
        string="Logistics Shipping Tracking URL",
        copy=False,
        readonly=True,
    )

    logistics_shipping_label_url = fields.Char(
        string="Logistics Shipping Label URL",
        copy=False,
        readonly=True,
    )

    logistics_shipping_cancelled = fields.Boolean(
        string="Logistics Shipping Cancelled",
        copy=False,
        readonly=True,
        default=False,
    )

    # ---------------------------------------------------------
    # RETURN SHIPMENT FIELDS
    # ---------------------------------------------------------

    logistics_return_shipment_id = fields.Char(
        string="Logistics Return Shipment ID",
        copy=False,
        readonly=True,
    )

    logistics_return_tracking_number = fields.Char(
        string="Logistics Return Tracking Number",
        copy=False,
        readonly=True,
    )

    logistics_return_status = fields.Char(
        string="Logistics Return Status",
        copy=False,
        readonly=True,
    )

    logistics_return_tracking_url = fields.Char(
        string="Logistics Return Tracking URL",
        copy=False,
        readonly=True,
    )

    logistics_return_label_url = fields.Char(
        string="Logistics Return Label URL",
        copy=False,
        readonly=True,
    )

    # ---------------------------------------------------------
    # API REQUEST
    # ---------------------------------------------------------

    def _logistics_shipping_request(
        self,
        method,
        endpoint,
        payload=None,
    ):
        self.ensure_one()

        config = self.env["ir.config_parameter"].sudo()

        base_url = (
            config.get_param(
                "logistics_integration.shipping_api_url"
            )
            or "http://127.0.0.1:5000"
        ).strip().rstrip("/")

        if not base_url:
            raise UserError(
                _("Please configure the Logistics Shipping API URL.")
            )

        url = base_url + endpoint

        try:
            response = requests.request(
                method=method,
                url=url,
                json=payload,
                timeout=20,
            )

            response.raise_for_status()

            data = response.json()

        except requests.RequestException as error:
            raise UserError(
                _("Logistics Shipping API connection failed:\n%s")
                % error
            )

        except ValueError:
            raise UserError(
                _("Logistics Shipping API returned invalid JSON.")
            )

        if not isinstance(data, dict):
            raise UserError(
                _("Logistics Shipping API returned an invalid response.")
            )

        if data.get("status") == "error":
            raise UserError(
                _("Logistics Shipping API Error:\n%s")
                % data.get("message", "Unknown error")
            )

        return data

    # ---------------------------------------------------------
    # BUILD SHIPMENT PAYLOAD
    # ---------------------------------------------------------

    def _logistics_build_shipment_payload(self):
        self.ensure_one()

        sale_order = self.sale_id

        customer = (
            sale_order.partner_id
            if sale_order
            else self.partner_id
        )

        shipping = self.partner_id

        if not shipping:
            raise UserError(
                _("Please select a delivery contact first.")
            )

        order_items = []
        packages = []
        seen_package_ids = set()

        for move in self.move_ids:

            if move.product_id and move.product_uom_qty > 0:
                order_items.append({
                    "product": move.product_id.display_name,
                    "quantity": move.product_uom_qty,
                    "uom": move.product_uom.name or "",
                })

            for move_line in move.move_line_ids:

                package = (
                    move_line.result_package_id
                    or move_line.package_id
                )

                if package and package.id not in seen_package_ids:
                    seen_package_ids.add(package.id)

                    packages.append({
                        "package_name": package.name,
                        "package_type": (
                            package.package_type_id.name
                            if package.package_type_id
                            else ""
                        ),
                    })

        currency_name = (
            sale_order.currency_id.name
            if sale_order and sale_order.currency_id
            else (
                self.company_id.currency_id.name
                if self.company_id and self.company_id.currency_id
                else ""
            )
        )

        payload = {
            "reference": self.name,
            "picking_reference": self.name,
            "picking_type": self.picking_type_id.name or "",
            "origin": self.origin or self.name,
            "sale_order_reference": (
                sale_order.name if sale_order else ""
            ),
            "customer": {
                "name": customer.name or "",
                "phone": customer.phone or "",
                "email": customer.email or "",
            },
            "recipient": {
                "name": shipping.name or "",
                "street": shipping.street or "",
                "street2": shipping.street2 or "",
                "city": shipping.city or "",
                "zip": shipping.zip or "",
                "country": shipping.country_id.code or "",
                "phone": shipping.phone or shipping.mobile or "",
            },
            "delivery_address": {
                "name": shipping.name or "",
                "street": shipping.street or "",
                "street2": shipping.street2 or "",
                "city": shipping.city or "",
                "zip": shipping.zip or "",
                "country": shipping.country_id.name or "",
            },
            "items": order_items,
            "packages": packages,
            "currency": currency_name,
        }

        return payload

    # ---------------------------------------------------------
    # CREATE ORIGINAL SHIPMENT
    # ---------------------------------------------------------

    def action_logistics_create_shipment(self):
        for picking in self:

            if picking.picking_type_code != "outgoing":
                raise UserError(
                    _("Logistics shipment creation is only available "
                      "for outgoing deliveries.")
                )

            if picking.logistics_shipment_id:
                raise UserError(
                    _("A Logistics shipment already exists for this delivery.")
                )

            payload = picking._logistics_build_shipment_payload()

            data = picking._logistics_shipping_request(
                "POST",
                "/api/shipments",
                payload,
            )

            shipment_id = data.get("shipment_id")
            tracking_number = data.get("tracking_number")

            if (
                data.get("status") != "success"
                or not shipment_id
                or not tracking_number
            ):
                raise UserError(
                    _("Logistics API did not return a valid shipment.")
                )

            picking.write({
                "logistics_shipment_id": str(shipment_id),
                "logistics_shipping_tracking_number": str(
                    tracking_number
                ),
                "logistics_shipping_status": data.get(
                    "shipment_status", "Created"
                ),
                "logistics_shipping_tracking_url": data.get(
                    "tracking_url", ""
                ),
                "logistics_shipping_label_url": data.get(
                    "label_url", ""
                ),
                "logistics_shipping_cancelled": False,
            })

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Logistics Shipment"),
                "message": _("Shipment created successfully."),
                "type": "success",
                "sticky": False,
            },
        }

    # ---------------------------------------------------------
    # UPDATE ORIGINAL TRACKING
    # ---------------------------------------------------------

    def action_logistics_update_tracking(self):
        for picking in self:

            if not picking.logistics_shipping_tracking_number:
                raise UserError(
                    _("No Logistics tracking number was found.")
                )

            data = picking._logistics_shipping_request(
                "GET",
                "/api/track/"
                + picking.logistics_shipping_tracking_number,
            )

            history = data.get("history", [])

            history_text = "\n".join(
                "%s | %s | %s" % (
                    item.get("date", ""),
                    item.get("status", ""),
                    item.get("description", ""),
                )
                for item in history
            )

            picking.write({
                "logistics_shipping_status": data.get("status"),
                "logistics_shipping_tracking_history": history_text,
            })

        return True

    # ---------------------------------------------------------
    # CANCEL ORIGINAL SHIPMENT
    # ---------------------------------------------------------

    def action_logistics_cancel_shipment(self):
        for picking in self:

            if not picking.logistics_shipment_id:
                raise UserError(
                    _("Logistics Shipment ID is missing.")
                )

            if picking.logistics_shipping_cancelled:
                raise UserError(
                    _("This Logistics shipment is already cancelled.")
                )

            if picking.logistics_shipping_status == "Delivered":
                raise UserError(
                    _("Delivered shipments cannot be cancelled.")
                )

            data = picking._logistics_shipping_request(
                "POST",
                "/api/shipments/%s/cancel"
                % picking.logistics_shipment_id,
            )

            picking.write({
                "logistics_shipping_status": data.get(
                    "shipment_status", "Cancelled"
                ),
                "logistics_shipping_cancelled": True,
            })

        return True

    # ---------------------------------------------------------
    # CREATE RETURN SHIPMENT
    # ---------------------------------------------------------

    def action_logistics_create_return(self):
        for picking in self:

            if not picking.logistics_shipment_id:
                raise UserError(
                    _("Create the original Logistics shipment first.")
                )

            if picking.logistics_shipping_cancelled:
                raise UserError(
                    _("Cancelled shipments cannot be returned.")
                )

            if picking.logistics_return_shipment_id:
                raise UserError(
                    _("A Logistics return shipment already exists.")
                )

            data = picking._logistics_shipping_request(
                "POST",
                "/api/shipments/%s/return"
                % picking.logistics_shipment_id,
            )

            return_shipment_id = data.get("shipment_id")
            return_tracking_number = data.get("tracking_number")

            if not return_shipment_id or not return_tracking_number:
                raise UserError(
                    _("Logistics API response is missing return "
                      "Shipment ID or Tracking Number.")
                )

            picking.write({
                "logistics_return_shipment_id": str(
                    return_shipment_id
                ),
                "logistics_return_tracking_number": str(
                    return_tracking_number
                ),
                "logistics_return_status": data.get(
                    "shipment_status", "Created"
                ),
                "logistics_return_tracking_url": data.get(
                    "tracking_url", ""
                ),
                "logistics_return_label_url": data.get(
                    "label_url", ""
                ),
            })

        return True

    # ---------------------------------------------------------
    # UPDATE RETURN TRACKING
    # ---------------------------------------------------------

    def action_logistics_update_return_tracking(self):
        for picking in self:

            if not picking.logistics_return_tracking_number:
                raise UserError(
                    _("No Logistics return tracking number was found.")
                )

            data = picking._logistics_shipping_request(
                "GET",
                "/api/track/"
                + picking.logistics_return_tracking_number,
            )

            picking.write({
                "logistics_return_status": data.get("status"),
            })

        return True

    # ---------------------------------------------------------
    # PRINT ORIGINAL LABEL
    # ---------------------------------------------------------

    def action_logistics_print_label(self):
        self.ensure_one()

        if not self.logistics_shipping_label_url:
            raise UserError(
                _("Logistics Shipping Label URL is missing.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": self.logistics_shipping_label_url,
            "target": "new",
        }

    # ---------------------------------------------------------
    # PRINT RETURN LABEL
    # ---------------------------------------------------------

    def action_logistics_print_return_label(self):
        self.ensure_one()

        if not self.logistics_return_label_url:
            raise UserError(
                _("Logistics Return Label URL is missing.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": self.logistics_return_label_url,
            "target": "new",
        }

    # ---------------------------------------------------------
    # OPEN ORIGINAL TRACKING
    # ---------------------------------------------------------

    def action_logistics_open_tracking(self):
        self.ensure_one()

        if not self.logistics_shipping_tracking_url:
            raise UserError(
                _("Logistics Tracking URL is missing.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": self.logistics_shipping_tracking_url,
            "target": "new",
        }

    # ---------------------------------------------------------
    # OPEN RETURN TRACKING
    # ---------------------------------------------------------

    def action_logistics_open_return_tracking(self):
        self.ensure_one()

        if not self.logistics_return_tracking_url:
            raise UserError(
                _("Logistics Return Tracking URL is missing.")
            )

        return {
            "type": "ir.actions.act_url",
            "url": self.logistics_return_tracking_url,
            "target": "new",
        }
