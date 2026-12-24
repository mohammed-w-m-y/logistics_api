
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import unquote
from io import BytesIO
from datetime import datetime, timezone
import json

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import code128


# ============================================================
# Phoenix Demo Mock Logistics API
# Odoo 19 Community Integration
# ============================================================

HOST = "127.0.0.1"
PORT = 5000

shipments = {}
next_shipment_number = 1001


# ============================================================
# Helper Functions
# ============================================================

def now():
    return datetime.now(timezone.utc).isoformat()


def send_error(message):
    return {
        "status": "error",
        "message": message,
    }


def create_shipment(order, is_return=False, original_shipment_id=None):
    global next_shipment_number

    shipment_id = f"SHIP-{next_shipment_number}"

    tracking_number = (
        f"TRACK-2026-{next_shipment_number - 1000:03d}"
    )

    tracking_url = (
        f"http://{HOST}:{PORT}/track/{tracking_number}"
    )

    label_url = (
        f"http://{HOST}:{PORT}/api/labels/{shipment_id}"
    )

    created_at = now()

    shipment = {
        "shipment_id": shipment_id,
        "tracking_number": tracking_number,
        "tracking_url": tracking_url,
        "label_url": label_url,
        "status": "Created",
        "created_at": created_at,
        "is_return": is_return,
        "original_shipment_id": original_shipment_id,
        "order": order,
        "history": [
            {
                "status": "Created",
                "description": (
                    "Return shipment created successfully."
                    if is_return
                    else "Shipment created successfully."
                ),
                "date": created_at,
            }
        ],
    }

    shipments[shipment_id] = shipment

    next_shipment_number += 1

    return shipment


def find_shipment_by_tracking(tracking_number):
    for shipment in shipments.values():
        if shipment["tracking_number"] == tracking_number:
            return shipment

    return None


# ============================================================
# HTTP Handler
# ============================================================

class LogisticsAPI(BaseHTTPRequestHandler):

    # --------------------------------------------------------
    # JSON Response
    # --------------------------------------------------------

    def send_json(self, status_code, data):
        body = json.dumps(
            data,
            ensure_ascii=False,
            indent=4,
        ).encode("utf-8")

        self.send_response(status_code)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8",
        )

        self.send_header(
            "Content-Length",
            str(len(body)),
        )

        self.end_headers()

        self.wfile.write(body)

    # --------------------------------------------------------
    # Read JSON Request
    # --------------------------------------------------------

    def read_json(self):
        try:
            content_length = int(
                self.headers.get("Content-Length", 0)
            )

            if content_length <= 0:
                return None

            body = self.rfile.read(content_length)

            return json.loads(
                body.decode("utf-8")
            )

        except (
            ValueError,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ):
            return None

    # ========================================================
    # POST Endpoints
    # ========================================================

    def do_POST(self):

        path = self.path.split("?", 1)[0]

        # ----------------------------------------------------
        # 1. Create Original Shipment
        # POST /api/shipments
        # ----------------------------------------------------

        if path == "/api/shipments":

            order = self.read_json()

            if not isinstance(order, dict):
                self.send_json(
                    400,
                    send_error("Invalid or missing JSON body."),
                )
                return

            shipment = create_shipment(order)

            print("\n" + "=" * 60)
            print("NEW PHOENIX SHIPMENT")
            print("=" * 60)

            print(
                json.dumps(
                    order,
                    indent=4,
                    ensure_ascii=False,
                )
            )

            print("Shipment ID:", shipment["shipment_id"])
            print("Tracking Number:", shipment["tracking_number"])
            print("Tracking URL:", shipment["tracking_url"])
            print("Label URL:", shipment["label_url"])

            self.send_json(
                200,
                {
                    "status": "success",
                    "shipment_id": shipment["shipment_id"],
                    "tracking_number": shipment["tracking_number"],
                    "tracking_url": shipment["tracking_url"],
                    "label_url": shipment["label_url"],
                    "shipment_status": shipment["status"],
                },
            )

            return

        # ----------------------------------------------------
        # 2. Cancel Shipment
        # POST /api/shipments/<shipment_id>/cancel
        # ----------------------------------------------------

        if (
            path.startswith("/api/shipments/")
            and path.endswith("/cancel")
        ):

            shipment_id = unquote(
                path[len("/api/shipments/"):-len("/cancel")]
            ).strip("/")

            shipment = shipments.get(shipment_id)

            if not shipment:
                self.send_json(
                    404,
                    send_error("Shipment not found."),
                )
                return

            if shipment["status"] == "Cancelled":
                self.send_json(
                    400,
                    send_error("Shipment is already cancelled."),
                )
                return

            if shipment["status"] == "Delivered":
                self.send_json(
                    400,
                    send_error("Delivered shipment cannot be cancelled."),
                )
                return

            shipment["status"] = "Cancelled"

            shipment["history"].append(
                {
                    "status": "Cancelled",
                    "description": "Shipment cancelled successfully.",
                    "date": now(),
                }
            )

            print("\nShipment cancelled:", shipment_id)

            self.send_json(
                200,
                {
                    "status": "success",
                    "shipment_id": shipment_id,
                    "shipment_status": "Cancelled",
                    "message": "Shipment cancelled successfully.",
                },
            )

            return

        # ----------------------------------------------------
        # 3. Create Return Shipment
        # POST /api/shipments/<shipment_id>/return
        # ----------------------------------------------------

        if (
            path.startswith("/api/shipments/")
            and path.endswith("/return")
        ):

            original_shipment_id = unquote(
                path[len("/api/shipments/"):-len("/return")]
            ).strip("/")

            original = shipments.get(
                original_shipment_id
            )

            if not original:
                self.send_json(
                    404,
                    send_error("Original shipment not found."),
                )
                return

            if original["status"] == "Cancelled":
                self.send_json(
                    400,
                    send_error("Cancelled shipment cannot be returned."),
                )
                return

            if original.get("is_return"):
                self.send_json(
                    400,
                    send_error("Return shipment cannot be returned again."),
                )
                return

            return_order = {
                "reference": "RETURN-" + original_shipment_id,
                "origin": original_shipment_id,
                "recipient": {
                    "name": "Original Sender",
                    "street": "Return to original sender",
                    "city": "Return Center",
                    "zip": "",
                    "country": "",
                    "phone": "",
                },
                "is_return": True,
                "original_shipment_id": original_shipment_id,
            }

            return_shipment = create_shipment(
                return_order,
                is_return=True,
                original_shipment_id=original_shipment_id,
            )

            print("\n" + "=" * 60)
            print("NEW PHOENIX RETURN SHIPMENT")
            print("=" * 60)

            print("Original Shipment:", original_shipment_id)
            print("Return Shipment:", return_shipment["shipment_id"])
            print("Return Tracking:", return_shipment["tracking_number"])

            self.send_json(
                200,
                {
                    "status": "success",
                    "shipment_id": return_shipment["shipment_id"],
                    "tracking_number": return_shipment["tracking_number"],
                    "tracking_url": return_shipment["tracking_url"],
                    "label_url": return_shipment["label_url"],
                    "shipment_status": return_shipment["status"],
                    "original_shipment_id": original_shipment_id,
                    "message": "Return shipment created successfully.",
                },
            )

            return

        # ----------------------------------------------------
        # 4. Update Shipment Status
        # POST /api/shipments/<shipment_id>/status
        # ----------------------------------------------------

        if (
            path.startswith("/api/shipments/")
            and path.endswith("/status")
        ):

            shipment_id = unquote(
                path[len("/api/shipments/"):-len("/status")]
            ).strip("/")

            shipment = shipments.get(shipment_id)

            if not shipment:
                self.send_json(
                    404,
                    send_error("Shipment not found."),
                )
                return

            data = self.read_json()

            if not isinstance(data, dict):
                self.send_json(
                    400,
                    send_error("Invalid JSON body."),
                )
                return

            new_status = data.get("status")

            valid_transitions = {
                "Created": ["In Transit"],
                "In Transit": ["Delivered"],
            }

            descriptions = {
                "In Transit": "Shipment is in transit.",
                "Delivered": "Shipment delivered successfully.",
            }

            current_status = shipment["status"]

            if new_status not in descriptions:
                self.send_json(
                    400,
                    send_error("Invalid shipment status."),
                )
                return

            if new_status not in valid_transitions.get(
                current_status, []
            ):
                self.send_json(
                    400,
                    send_error(
                        f"Cannot change status from {current_status} "
                        f"to {new_status}."
                    ),
                )
                return

            shipment["status"] = new_status

            shipment["history"].append(
                {
                    "status": new_status,
                    "description": descriptions[new_status],
                    "date": now(),
                }
            )

            print(
                f"\nShipment {shipment_id} status changed "
                f"to {new_status}"
            )

            self.send_json(
                200,
                {
                    "status": "success",
                    "shipment_id": shipment_id,
                    "tracking_number": shipment["tracking_number"],
                    "shipment_status": new_status,
                    "message": "Shipment status updated successfully.",
                },
            )

            return

        # ----------------------------------------------------
        # Unknown POST Endpoint
        # ----------------------------------------------------

        self.send_json(
            404,
            send_error("Endpoint not found."),
        )

    # ========================================================
    # GET Endpoints
    # ========================================================

    def do_GET(self):

        path = self.path.split("?", 1)[0]

        # ----------------------------------------------------
        # 1. Tracking API
        # GET /api/track/<tracking_number>
        # ----------------------------------------------------

        if path.startswith("/api/track/"):

            tracking_number = unquote(
                path[len("/api/track/"):]
            ).strip("/")

            shipment = find_shipment_by_tracking(
                tracking_number
            )

            if not shipment:
                self.send_json(
                    404,
                    send_error("Tracking number not found."),
                )
                return

            self.send_json(
                200,
                {
                    "status": shipment["status"],
                    "shipment_id": shipment["shipment_id"],
                    "tracking_number": shipment["tracking_number"],
                    "created_at": shipment["created_at"],
                    "is_return": shipment["is_return"],
                    "original_shipment_id": shipment["original_shipment_id"],
                    "history": shipment["history"],
                },
            )

            return

        # ----------------------------------------------------
        # 2. Tracking HTML Page
        # GET /track/<tracking_number>
        # ----------------------------------------------------

        if path.startswith("/track/"):

            tracking_number = unquote(
                path[len("/track/"):]
            ).strip("/")

            shipment = find_shipment_by_tracking(
                tracking_number
            )

            if not shipment:
                self.send_error(
                    404,
                    "Tracking number not found.",
                )
                return

            history_html = ""

            for event in shipment["history"]:

                history_html += (
                    "<li>"
                    f"<b>{event['status']}</b> - "
                    f"{event['description']} "
                    f"({event['date']})"
                    "</li>"
                )

            html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Phoenix Demo Tracking</title>

                <style>
                    body {{
                        font-family: Arial, sans-serif;
                        background: #f4f6f8;
                        margin: 40px;
                    }}

                    .container {{
                        max-width: 750px;
                        margin: auto;
                        background: white;
                        padding: 30px;
                        border-radius: 10px;
                        box-shadow: 0 2px 10px #ddd;
                    }}

                    h1 {{
                        color: #143c70;
                    }}

                    .status {{
                        font-size: 22px;
                        font-weight: bold;
                        color: #168044;
                    }}

                    li {{
                        margin-bottom: 15px;
                    }}
                </style>
            </head>

            <body>
                <div class="container">

                    <h1>Phoenix Demo Tracking</h1>

                    <p>
                        <b>Shipment ID:</b>
                        {shipment['shipment_id']}
                    </p>

                    <p>
                        <b>Tracking Number:</b>
                        {shipment['tracking_number']}
                    </p>

                    <p class="status">
                        Current Status: {shipment['status']}
                    </p>

                    <p>
                        <b>Return Shipment:</b>
                        {shipment['is_return']}
                    </p>

                    <p>
                        <b>Original Shipment:</b>
                        {shipment['original_shipment_id'] or '-'}
                    </p>

                    <h2>Shipment History</h2>

                    <ul>
                        {history_html}
                    </ul>

                    <p>
                        Phoenix Demo - Local Mock Logistics API
                    </p>

                </div>
            </body>
            </html>
            """

            body = html.encode("utf-8")

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/html; charset=utf-8",
            )

            self.send_header(
                "Content-Length",
                str(len(body)),
            )

            self.end_headers()

            self.wfile.write(body)

            return

        # ----------------------------------------------------
        # 3. Shipping Label PDF
        # GET /api/labels/<shipment_id>
        # ----------------------------------------------------

        if path.startswith("/api/labels/"):

            shipment_id = unquote(
                path[len("/api/labels/"):]
            ).strip("/")

            shipment = shipments.get(shipment_id)

            if not shipment:
                self.send_json(
                    404,
                    send_error("Shipment not found."),
                )
                return

            pdf_buffer = BytesIO()

            pdf = canvas.Canvas(
                pdf_buffer,
                pagesize=A4,
            )

            width, height = A4

            order = shipment.get("order", {})

            recipient = order.get(
                "recipient", {}
            )

            recipient_name = recipient.get(
                "name", "Demo Customer"
            )

            street = recipient.get(
                "street", ""
            )

            city = recipient.get(
                "city", ""
            )

            zip_code = recipient.get(
                "zip", ""
            )

            country = recipient.get(
                "country", ""
            )

            phone = recipient.get(
                "phone", ""
            )

            pdf.setTitle(
                f"Phoenix Demo Label {shipment_id}"
            )

            pdf.setFont(
                "Helvetica-Bold",
                20,
            )

            pdf.drawString(
                50,
                height - 55,
                "PHOENIX DEMO",
            )

            pdf.setFont(
                "Helvetica-Bold",
                15,
            )

            pdf.drawString(
                50,
                height - 95,
                "SHIPPING LABEL",
            )

            pdf.line(
                50,
                height - 110,
                width - 50,
                height - 110,
            )

            pdf.setFont(
                "Helvetica-Bold",
                11,
            )

            pdf.drawString(
                50,
                height - 145,
                "SHIPMENT INFORMATION",
            )

            pdf.setFont(
                "Helvetica",
                11,
            )

            pdf.drawString(
                50,
                height - 170,
                f"Shipment ID: {shipment_id}",
            )

            pdf.drawString(
                50,
                height - 190,
                f"Tracking Number: {shipment['tracking_number']}",
            )

            pdf.drawString(
                50,
                height - 210,
                f"Status: {shipment['status']}",
            )

            pdf.drawString(
                50,
                height - 230,
                f"Return Shipment: {shipment['is_return']}",
            )

            pdf.drawString(
                50,
                height - 250,
                f"Original Shipment: "
                f"{shipment['original_shipment_id'] or '-'}",
            )

            pdf.setFont(
                "Helvetica-Bold",
                11,
            )

            pdf.drawString(
                50,
                height - 285,
                "RECIPIENT",
            )

            pdf.setFont(
                "Helvetica",
                11,
            )

            pdf.drawString(
                50,
                height - 310,
                f"Name: {recipient_name}",
            )

            pdf.drawString(
                50,
                height - 330,
                f"Street: {street}",
            )

            pdf.drawString(
                50,
                height - 350,
                f"City: {city}",
            )

            pdf.drawString(
                50,
                height - 370,
                f"ZIP: {zip_code}",
            )

            pdf.drawString(
                50,
                height - 390,
                f"Country: {country}",
            )

            pdf.drawString(
                50,
                height - 410,
                f"Phone: {phone}",
            )

            barcode = code128.Code128(
                shipment["tracking_number"],
                barHeight=55,
                barWidth=1.2,
            )

            barcode.drawOn(
                pdf,
                50,
                height - 490,
            )

            pdf.setFont(
                "Helvetica",
                9,
            )

            pdf.drawString(
                50,
                height - 510,
                shipment["tracking_number"],
            )

            pdf.line(
                50,
                height - 535,
                width - 50,
                height - 535,
            )

            pdf.setFont(
                "Helvetica-Oblique",
                9,
            )

            pdf.drawString(
                50,
                height - 560,
                "Demo label - Not valid for real-world shipping.",
            )

            pdf.save()

            pdf_data = pdf_buffer.getvalue()

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "application/pdf",
            )

            self.send_header(
                "Content-Disposition",
                f'inline; filename="{shipment_id}_label.pdf"',
            )

            self.send_header(
                "Content-Length",
                str(len(pdf_data)),
            )

            self.end_headers()

            self.wfile.write(pdf_data)

            return

        # ----------------------------------------------------
        # Unknown GET Endpoint
        # ----------------------------------------------------

        self.send_json(
            404,
            send_error("Endpoint not found."),
        )

    # ========================================================
    # Logging
    # ========================================================

    def log_message(self, format, *args):

        print(
            f"[{self.log_date_time_string()}] "
            f"{format % args}"
        )


# ============================================================
# Start Server
# ============================================================

if __name__ == "__main__":

    server = HTTPServer(
        (HOST, PORT),
        LogisticsAPI,
    )

    print("=" * 60)
    print("PHOENIX DEMO MOCK LOGISTICS API")
    print("=" * 60)
    print(f"Server running at http://{HOST}:{PORT}")
    print()
    print("POST /api/shipments")
    print("POST /api/shipments/<shipment_id>/cancel")
    print("POST /api/shipments/<shipment_id>/return")
    print("POST /api/shipments/<shipment_id>/status")
    print("GET  /api/track/<tracking_number>")
    print("GET  /track/<tracking_number>")
    print("GET  /api/labels/<shipment_id>")
    print("=" * 60)

    try:
        server.serve_forever()

    except KeyboardInterrupt:
        print("\nPhoenix Demo Mock API stopped.")

    finally:
        server.server_close()
