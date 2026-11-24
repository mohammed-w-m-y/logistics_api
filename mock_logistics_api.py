
from http.server import HTTPServer, BaseHTTPRequestHandler
import json


class LogisticsAPI(BaseHTTPRequestHandler):

    def do_POST(self):
        if self.path == "/api/shipments":

            content_length = int(self.headers["Content-Length"])
            body = self.rfile.read(content_length)

            order = json.loads(body.decode("utf-8"))

            print("\nNew shipment received!")
            print(json.dumps(order, indent=4))

            response = {
                "shipment_id": "SHIP-1001",
                "tracking_number": "TRACK-2026-001",
                "status": "success"
            }

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            self.wfile.write(
                json.dumps(response).encode("utf-8")
            )

        else:
            self.send_error(404)


server = HTTPServer(("127.0.0.1", 5000), LogisticsAPI)

print("Mock Logistics API is running on port 5000...")

server.serve_forever()
