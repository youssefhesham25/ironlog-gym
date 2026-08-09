#!/usr/bin/env python3
"""
IRONLOG Gym Management System - REST API Server
Version: 1.0
Port: 5000 (Default)
"""

import json
import re
import sys
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import db

BASE_DIR = Path(__file__).parent.parent.resolve()

# Force UTF-8 encoding for console
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

class JSONRequestHandler(BaseHTTPRequestHandler):
    """Custom HTTP handler with REST route dispatching and CORS support."""
    
    def _set_headers(self, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def _read_json_body(self):
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length).decode('utf-8')
        return json.loads(body)

    def _respond(self, data, status=200):
        self._set_headers(status)
        response_bytes = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
        self.wfile.write(response_bytes)

    def _error(self, message, status=400):
        self._respond({"error": message, "status": "Error"}, status=status)

    def do_OPTIONS(self):
        """Handles CORS preflight requests."""
        self._set_headers(204)

    def do_GET(self):
        """Route handler for GET requests."""
        parsed_url = urlparse(self.path)
        path = parsed_url.path.rstrip('/')
        query_params = parse_qs(parsed_url.query)
        
        # Helper to get single query parameter
        def get_param(key, default=None):
            return query_params.get(key, [default])[0]

        try:
            # Serve Static index.html website at root
            if path in ("", "/"):
                index_path = BASE_DIR / "index.html"
                if index_path.exists():
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.end_headers()
                    with open(index_path, 'rb') as f:
                        self.wfile.write(f.read())
                    return

            # Health check
            if path == "/api/health":
                return self._respond({"status": "Healthy", "service": "IRONLOG REST API", "version": "1.0"})

            # Dashboard Operational Stats
            if path == "/api/dashboard":
                return self._respond({"status": "Success", "data": db.get_dashboard_stats()})

            # Members List & Search
            if path == "/api/members":
                q = get_param("q")
                status = get_param("status")
                plan_id = get_param("plan_id")
                trainer_id = get_param("trainer_id")
                members = db.get_members(query=q, status=status, plan_id=plan_id, trainer_id=trainer_id)
                return self._respond({"status": "Success", "count": len(members), "data": members})

            # Get Member Profile by ID
            match_member = re.match(r"^/api/members/(\d+)$", path)
            if match_member:
                member_id = int(match_member.group(1))
                member = db.get_member_by_id(member_id)
                if not member:
                    return self._error(f"Member ID {member_id} not found", status=44)
                return self._respond({"status": "Success", "data": member})

            # Attendance: Live Occupancy
            if path == "/api/attendance/current":
                occupancy = db.get_current_occupancy()
                return self._respond({"status": "Success", "inside_count": len(occupancy), "data": occupancy})

            # Attendance: Today's Attendance Log
            if path == "/api/attendance/today":
                attendance = db.get_today_attendance()
                return self._respond({"status": "Success", "count": len(attendance), "data": attendance})

            # Plans List
            if path == "/api/plans":
                plans = db.get_plans()
                return self._respond({"status": "Success", "count": len(plans), "data": plans})

            # Trainers List
            if path == "/api/trainers":
                trainers = db.get_trainers()
                return self._respond({"status": "Success", "count": len(trainers), "data": trainers})

            # Reports: Daily
            if path == "/api/reports/daily":
                report = db.get_daily_report()
                return self._respond({"status": "Success", "data": report})

            # Reports: Monthly
            if path == "/api/reports/monthly":
                report = db.get_monthly_report()
                return self._respond({"status": "Success", "data": report})

            # Reports: Peak Hours
            if path == "/api/reports/peak-hours":
                report = db.get_peak_hours_report()
                return self._respond({"status": "Success", "data": report})

            # Expiry Alerts
            if path == "/api/alerts":
                alerts = db.get_alerts()
                return self._respond({"status": "Success", "count": len(alerts), "data": alerts})

            return self._error(f"Route '{path}' not found", status=404)

        except Exception as e:
            return self._error(str(e), status=500)

    def do_POST(self):
        """Route handler for POST requests."""
        parsed_url = urlparse(self.path)
        path = parsed_url.path.rstrip('/')

        try:
            body = self._read_json_body()

            # Member Registration via Stored Procedure
            if path == "/api/members/register":
                required = ["full_name", "phone", "plan_id"]
                for f in required:
                    if f not in body or not body[f]:
                        return self._error(f"Missing required field: '{f}'")
                        
                res = db.register_member_sp(
                    full_name=body.get("full_name"),
                    phone=body.get("phone"),
                    email=body.get("email"),
                    date_of_birth=body.get("date_of_birth"),
                    gender=body.get("gender"),
                    address=body.get("address"),
                    plan_id=int(body.get("plan_id")),
                    trainer_id=int(body["trainer_id"]) if body.get("trainer_id") else None
                )
                return self._respond({"status": "Success", "message": "Member registered successfully", "data": res}, status=201)

            # Attendance Check-In
            if path == "/api/attendance/check-in":
                member_id = body.get("member_id")
                if not member_id:
                    return self._error("Field 'member_id' is required.")
                res = db.record_check_in(int(member_id))
                return self._respond({"status": "Success", "message": "Check-in recorded", "data": res}, status=201)

            # Attendance Check-Out
            if path == "/api/attendance/check-out":
                attendance_id = body.get("attendance_id")
                member_id = body.get("member_id")
                res = db.record_check_out(
                    attendance_id=int(attendance_id) if attendance_id else None,
                    member_id=int(member_id) if member_id else None
                )
                return self._respond({"status": "Success", "message": "Check-out recorded successfully"})

            # Create Plan
            if path == "/api/plans":
                plan_id = db.create_plan(
                    name=body["name"],
                    duration_months=int(body["duration_months"]),
                    price=float(body["price"]),
                    description=body.get("description", "")
                )
                return self._respond({"status": "Success", "plan_id": plan_id}, status=201)

            # Create Trainer
            if path == "/api/trainers":
                trainer_id = db.create_trainer(
                    full_name=body["full_name"],
                    phone=body.get("phone"),
                    email=body.get("email"),
                    specialization=body.get("specialization")
                )
                return self._respond({"status": "Success", "trainer_id": trainer_id}, status=201)

            return self._error(f"Route '{path}' not found", status=404)

        except ValueError as ve:
            return self._error(str(ve), status=400)
        except Exception as e:
            return self._error(str(e), status=500)

    def do_PUT(self):
        """Route handler for PUT requests."""
        parsed_url = urlparse(self.path)
        path = parsed_url.path.rstrip('/')

        try:
            body = self._read_json_body()

            # Update Member Profile
            match_member = re.match(r"^/api/members/(\d+)$", path)
            if match_member:
                member_id = int(match_member.group(1))
                success = db.update_member(
                    member_id=member_id,
                    full_name=body.get("full_name"),
                    phone=body.get("phone"),
                    email=body.get("email"),
                    address=body.get("address"),
                    gender=body.get("gender")
                )
                if not success:
                    return self._error(f"Member ID {member_id} not found", status=404)
                return self._respond({"status": "Success", "message": "Member details updated"})

            return self._error(f"Route '{path}' not found", status=404)
        except Exception as e:
            return self._error(str(e), status=500)

    def do_PATCH(self):
        """Route handler for PATCH requests."""
        parsed_url = urlparse(self.path)
        path = parsed_url.path.rstrip('/')

        try:
            body = self._read_json_body()

            # Update Member Status
            match_status = re.match(r"^/api/members/(\d+)/status$", path)
            if match_status:
                member_id = int(match_status.group(1))
                status = body.get("status")
                if not status:
                    return self._error("Field 'status' is required.")
                success = db.set_member_status(member_id, status)
                if not success:
                    return self._error(f"Member ID {member_id} not found", status=404)
                return self._respond({"status": "Success", "message": f"Member status updated to '{status}'"})

            return self._error(f"Route '{path}' not found", status=404)
        except Exception as e:
            return self._error(str(e), status=500)

def run_server(port=5000):
    """Starts the REST API server."""
    server_address = ('', port)
    httpd = HTTPServer(server_address, JSONRequestHandler)
    print(f"==================================================", flush=True)
    print(f"IRONLOG REST API Server active on http://localhost:{port}", flush=True)
    print(f"==================================================", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...", flush=True)
        httpd.server_close()

if __name__ == "__main__":
    port = 5000
    if len(sys.argv) > 1:
        port = int(sys.argv[1])
    run_server(port)
