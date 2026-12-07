"""Streamlit adapters for the dedicated, tenant-scoped institute operations APIs.

The old generic operational register remains available for historical compatibility.
New live workspace reads and writes are routed through typed models and lifecycle actions.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation


BASE = "/api/institute-operations/"


def _list(api_request, path: str) -> list[dict]:
    results = []
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        payload = api_request("GET", f"{path}{separator}page={page}")
        if isinstance(payload, dict) and "results" in payload:
            results.extend(payload["results"])
            if not payload.get("next"):
                break
            page += 1
        elif isinstance(payload, list):
            results.extend(payload)
            break
        else:
            break
    return results


def _one(rows, field: str, value: str):
    target = str(value or "").strip().casefold()
    return next((row for row in rows if str(row.get(field, "")).strip().casefold() == target), None)


def _need(row, message: str):
    if row is None:
        raise RuntimeError(message)
    return row


def _integer(value, label: str, minimum: int = 1, maximum: int = 1000000) -> int:
    try:
        result = int(str(value).strip())
    except (TypeError, ValueError):
        raise RuntimeError(f"{label} must be a whole number.")
    if result < minimum or result > maximum:
        raise RuntimeError(f"{label} must be between {minimum} and {maximum}.")
    return result


def _row(record, kind: str, reference: str, title: str, state: str, fields: dict):
    return {
        "id": str(record["id"]),
        "record_type": kind,
        "reference": str(reference or ""),
        "title": str(title or kind.replace("_", " ").title()),
        "status": str(state or "active"),
        "payload": {"source_fields": fields},
    }


def load_workspace_records(module: str, api_request) -> list[dict]:
    """Load typed domain records and adapt them to Northstar's common register view."""
    if module == "library":
        books = _list(api_request, BASE + "library-books/")
        copies = _list(api_request, BASE + "library-copies/")
        loans = _list(api_request, BASE + "library-loans/")
        reservations = _list(api_request, BASE + "library-reservations/")
        students = _list(api_request, "/api/students/")
        book_map = {str(item["id"]): item for item in books}
        copy_map = {str(item["id"]): item for item in copies}
        student_map = {str(item["id"]): item for item in students}
        rows = []
        for book in books:
            book_copies = [copy for copy in copies if str(copy.get("book")) == str(book["id"])]
            rows.append(_row(book, "book", book.get("reference"), book.get("title"), book.get("status"), {
                "accession": book.get("reference"), "title": book.get("title"),
                "author": book.get("author"), "isbn": book.get("isbn"),
                "category": book.get("subject"), "copies": len(book_copies),
            }))
        for copy in copies:
            book = book_map.get(str(copy.get("book")), {})
            rows.append(_row(copy, "copy", copy.get("barcode"), f'{book.get("title", "Library copy")} · {copy.get("barcode", "")}', copy.get("status"), {
                "book_reference": book.get("reference"), "barcode": copy.get("barcode"),
                "shelf_location": copy.get("shelf_location"), "condition": copy.get("condition"),
                "last_verified_on": copy.get("last_verified_on"),
            }))
        for loan in loans:
            copy = copy_map.get(str(loan.get("copy")), {})
            book = book_map.get(str(copy.get("book")), {})
            student = student_map.get(str(loan.get("student")), {})
            state = (
                "overdue" if loan.get("status") == "open" and loan.get("due_on") and str(loan.get("due_on")) < date.today().isoformat()
                else "on_loan" if loan.get("status") == "open" else loan.get("status")
            )
            rows.append(_row(loan, "loan", loan.get("reference"), book.get("title", "Library loan"), state, {
                "book_reference": book.get("reference"), "borrower_id": student.get("admission_number") or loan.get("borrower_name"),
                "issued_on": loan.get("issued_on"), "due_on": loan.get("due_on"),
                "renewal_count": loan.get("renewal_count", 0), "barcode": copy.get("barcode"),
            }))
        for reservation in reservations:
            book = book_map.get(str(reservation.get("book")), {})
            student = student_map.get(str(reservation.get("student")), {})
            allocated_copy = copy_map.get(str(reservation.get("copy")), {})
            rows.append(_row(reservation, "reservation", reservation.get("reference"), book.get("title", "Reservation"), reservation.get("status"), {
                "book_reference": book.get("reference"), "borrower_id": student.get("admission_number"),
                "reserved_on": reservation.get("requested_on"), "expires_on": reservation.get("expires_on"),
                "allocated_barcode": allocated_copy.get("barcode"),
            }))
        return rows

    if module == "transport":
        vehicles = _list(api_request, BASE + "transport-vehicles/")
        drivers = _list(api_request, BASE + "transport-drivers/")
        routes = _list(api_request, BASE + "transport-routes/")
        stops = _list(api_request, BASE + "transport-stops/")
        allocations = _list(api_request, BASE + "transport-allocations/")
        inspections = _list(api_request, BASE + "transport-inspections/")
        staff = _list(api_request, "/api/staff/")
        students = _list(api_request, "/api/students/")
        vehicle_map = {str(item["id"]): item for item in vehicles}
        staff_map = {str(item["id"]): item for item in staff}
        student_map = {str(item["id"]): item for item in students}
        route_map = {str(item["id"]): item for item in routes}
        rows = []
        for vehicle in vehicles:
            rows.append(_row(vehicle, "vehicle", vehicle.get("registration"), vehicle.get("make_model") or vehicle.get("registration"), vehicle.get("status"), {
                "registration": vehicle.get("registration"), "name": vehicle.get("make_model"),
                "vehicle_type": vehicle.get("vehicle_type"), "capacity": vehicle.get("capacity"),
                "inspection_due": vehicle.get("inspection_due_on"),
            }))
        for driver in drivers:
            profile = staff_map.get(str(driver.get("staff")), {})
            rows.append(_row(driver, "driver", profile.get("employee_number"), profile.get("full_name"), driver.get("status"), {
                "staff_code": profile.get("employee_number"), "full_name": profile.get("full_name"),
                "licence_reference": driver.get("licence_reference"), "phone": driver.get("contact_phone"),
            }))
        for route in routes:
            route_stops = sorted([item for item in stops if str(item.get("route")) == str(route["id"])], key=lambda item: item.get("sequence", 0))
            vehicle = vehicle_map.get(str(route.get("vehicle")), {})
            rows.append(_row(route, "route", route.get("code"), route.get("name"), route.get("status"), {
                "route_code": route.get("code"), "name": route.get("name"),
                "stops": ", ".join(item.get("name", "") for item in route_stops),
                "departure": route.get("starts_at"), "capacity": route.get("capacity_override") or vehicle.get("capacity"),
            }))
        for allocation in allocations:
            route = route_map.get(str(allocation.get("route")), {})
            student = student_map.get(str(allocation.get("student")), {})
            stop = next((item for item in stops if str(item["id"]) == str(allocation.get("pickup_stop"))), {})
            rows.append(_row(allocation, "allocation", allocation.get("reference"), student.get("admission_number", "Student allocation") if student else "Student allocation", allocation.get("status"), {
                "student_id": student.get("admission_number") if student else "",
                "route_code": route.get("code"), "pickup_stop": stop.get("name"),
            }))
        for inspection in inspections:
            vehicle = vehicle_map.get(str(inspection.get("vehicle")), {})
            rows.append(_row(inspection, "inspection", inspection.get("reference"), vehicle.get("registration", "Vehicle inspection"), inspection.get("outcome"), {
                "registration": vehicle.get("registration"), "inspected_on": inspection.get("inspected_on"),
                "next_due": inspection.get("next_due_on"), "outcome": inspection.get("outcome"),
            }))
        return rows

    if module in {"facilities", "settings"}:
        buildings = _list(api_request, BASE + "facility-buildings/")
        spaces = _list(api_request, BASE + "facility-spaces/")
        assets = _list(api_request, BASE + "facility-assets/")
        work = _list(api_request, BASE + "maintenance-work-orders/")
        inspections = _list(api_request, BASE + "facility-inspections/")
        building_map = {str(item["id"]): item for item in buildings}
        space_map = {str(item["id"]): item for item in spaces}
        staff = _list(api_request, "/api/staff/")
        staff_map = {str(item["id"]): item for item in staff}
        rows = []
        for building in buildings:
            rows.append(_row(building, "building", building.get("code"), building.get("name"), building.get("status"), {
                "code": building.get("code"), "name": building.get("name"), "address": building.get("address"),
            }))
        for space in spaces:
            building = building_map.get(str(space.get("building_record")), {})
            rows.append(_row(space, "space", space.get("code"), space.get("name"), space.get("status"), {
                "code": space.get("code"), "name": space.get("name"),
                "building": building.get("name") or space.get("building"),
                "space_type": space.get("space_type"), "capacity": space.get("capacity"),
            }))
        for asset in assets:
            space = space_map.get(str(asset.get("space")), {})
            rows.append(_row(asset, "asset", asset.get("asset_tag"), asset.get("name"), asset.get("condition"), {
                "code": asset.get("asset_tag"), "name": asset.get("name"),
                "location": space.get("name"), "condition": asset.get("condition"),
            }))
        for order in work:
            space = space_map.get(str(order.get("space")), {})
            rows.append(_row(order, "maintenance", order.get("reference"), order.get("title"), order.get("status"), {
                "ticket": order.get("reference"), "location": space.get("name"),
                "description": order.get("description"), "priority": order.get("priority"),
                "due_on": order.get("due_on"),
                "assigned_to": staff_map.get(str(order.get("assigned_to")), {}).get("full_name"),
            }))
        for inspection in inspections:
            space = space_map.get(str(inspection.get("space")), {})
            rows.append(_row(inspection, "inspection", inspection.get("reference"), space.get("name", "Facility inspection"), inspection.get("outcome"), {
                "location": space.get("name"), "scheduled_on": inspection.get("scheduled_on"),
                "completed_on": inspection.get("completed_on"), "outcome": inspection.get("outcome"),
            }))
        return rows

    if module == "hr":
        staff = _list(api_request, "/api/staff/")
        attendance = _list(api_request, BASE + "staff-attendance/")
        leave = _list(api_request, BASE + "leave-requests/")
        runs = _list(api_request, BASE + "payroll-runs/")
        slips = _list(api_request, BASE + "payslips/")
        staff_map = {str(item["id"]): item for item in staff}
        run_map = {str(item["id"]): item for item in runs}
        rows = []
        for person in staff:
            rows.append(_row(person, "employee", person.get("employee_number"), person.get("full_name"), person.get("profile_status", "active"), {
                "employee_number": person.get("employee_number"), "full_name": person.get("full_name"),
                "job_title": person.get("job_title"), "department": person.get("department_name") or person.get("department"),
                "email": person.get("email"),
            }))
        for entry in attendance:
            person = staff_map.get(str(entry.get("staff")), {})
            rows.append(_row(entry, "attendance", entry.get("reference"), person.get("full_name", "Staff attendance"), entry.get("attendance_status"), {
                "employee_number": person.get("employee_number"), "attendance_date": entry.get("attendance_date"),
                "check_in": entry.get("check_in"), "check_out": entry.get("check_out"),
                "attendance_status": entry.get("attendance_status"),
            }))
        for request in leave:
            person = staff_map.get(str(request.get("staff")), {})
            state = "pending_approval" if request.get("status") == "pending" else request.get("status")
            rows.append(_row(request, "leave", request.get("reference"), person.get("full_name", "Leave request"), state, {
                "employee_number": person.get("employee_number"), "leave_type": request.get("leave_type"),
                "start_date": request.get("starts_on"), "end_date": request.get("ends_on"),
                "reason": request.get("reason"),
            }))
        for run in runs:
            rows.append(_row(run, "payroll", run.get("reference"), f'{run.get("period_starts_on")} – {run.get("period_ends_on")}', run.get("status"), {
                "reference": run.get("reference"), "period_starts_on": run.get("period_starts_on"),
                "period_ends_on": run.get("period_ends_on"), "payslips": sum(1 for slip in slips if str(slip.get("payroll_run")) == str(run["id"])),
            }))
        for slip in slips:
            person = staff_map.get(str(slip.get("staff")), {})
            run = run_map.get(str(slip.get("payroll_run")), {})
            rows.append(_row(slip, "payslip", slip.get("reference"), person.get("full_name", "Payslip"), run.get("status"), {
                "employee_number": person.get("employee_number"), "period": run.get("reference"),
                "base_pay": slip.get("base_pay"), "allowances": slip.get("allowances"),
                "deductions": slip.get("deductions"), "net_pay": slip.get("net_pay"),
            }))
        return rows

    if module == "inventory":
        items = _list(api_request, BASE + "inventory-items/")
        movements = _list(api_request, BASE + "inventory-movements/")
        item_map = {str(item["id"]): item for item in items}
        rows = []
        for item in items:
            rows.append(_row(item, "item", item.get("sku"), item.get("name"), item.get("status"), {
                "code": item.get("sku"), "name": item.get("name"), "category": item.get("category"),
                "unit": item.get("unit"), "reorder_level": item.get("reorder_level"),
            }))
        for movement in movements:
            item = item_map.get(str(movement.get("item")), {})
            rows.append(_row(movement, "movement", movement.get("reference"), item.get("name", "Stock movement"), movement.get("movement_type"), {
                "item_code": item.get("sku"), "movement_type": movement.get("movement_type"),
                "quantity": movement.get("quantity"), "destination": movement.get("notes"),
                "adjustment_direction": movement.get("adjustment_direction"),
            }))
        return rows

    if module == "procurement":
        suppliers = _list(api_request, BASE + "suppliers/")
        requests = _list(api_request, BASE + "purchase-requests/")
        orders = _list(api_request, BASE + "purchase-orders/")
        lines = _list(api_request, BASE + "purchase-order-lines/")
        receipts = _list(api_request, BASE + "goods-receipts/")
        receipt_lines = _list(api_request, BASE + "goods-receipt-lines/")
        supplier_map = {str(item["id"]): item for item in suppliers}
        order_map = {str(item["id"]): item for item in orders}
        rows = []
        for supplier in suppliers:
            rows.append(_row(supplier, "supplier", supplier.get("code"), supplier.get("name"), supplier.get("status"), {
                "code": supplier.get("code"), "name": supplier.get("name"),
                "contact": supplier.get("contact_name"), "email": supplier.get("email"),
            }))
        for item in requests:
            state = "pending_approval" if item.get("status") == "submitted" else item.get("status")
            rows.append(_row(item, "request", item.get("reference"), item.get("title"), state, {
                "reference": item.get("reference"), "title": item.get("title"),
                "department": item.get("department"), "justification": item.get("justification"),
                "needed_by": item.get("needed_by"),
            }))
        for order in orders:
            supplier = supplier_map.get(str(order.get("supplier")), {})
            order_lines = [line for line in lines if str(line.get("purchase_order")) == str(order["id"])]
            rows.append(_row(order, "purchase_order", order.get("reference"), supplier.get("name", "Purchase order"), order.get("status"), {
                "supplier_code": supplier.get("code"), "description": "; ".join(line.get("description", "") for line in order_lines),
                "order_date": order.get("ordered_on"), "approval_status": order.get("status"),
                "subtotal": order.get("subtotal"),
            }))
        for receipt in receipts:
            order = order_map.get(str(receipt.get("purchase_order")), {})
            linked_lines = [line for line in receipt_lines if str(line.get("receipt")) == str(receipt["id"])]
            rows.append(_row(receipt, "goods_receipt", receipt.get("reference"), order.get("reference", "Goods receipt"), "posted", {
                "purchase_order_reference": order.get("reference"),
                "received_on": receipt.get("received_on"),
                "line_count": len(linked_lines),
                "quantity_received": sum(float(line.get("quantity_received", 0) or 0) for line in linked_lines),
            }))
        return rows

    if module == "visitors":
        visitors = _list(api_request, BASE + "visitor-profiles/")
        visits = _list(api_request, BASE + "visitor-visits/")
        staff = _list(api_request, "/api/staff/")
        visitor_map = {str(item["id"]): item for item in visitors}
        staff_map = {str(item["id"]): item for item in staff}
        rows = []
        for visitor in visitors:
            rows.append(_row(visitor, "visitor", visitor.get("reference"), visitor.get("full_name"), visitor.get("status"), {
                "reference": visitor.get("reference"), "full_name": visitor.get("full_name"),
                "organisation": visitor.get("organisation"), "contact": visitor.get("phone"),
                "anonymised": bool(visitor.get("anonymised_at")),
            }))
        for visit in visits:
            visitor = visitor_map.get(str(visit.get("visitor")), {})
            rows.append(_row(visit, "visit", visit.get("reference"), visitor.get("full_name", "Visitor visit"), visit.get("status"), {
                "visitor_reference": visitor.get("reference"),
                "host": staff_map.get(str(visit.get("host")), {}).get("full_name", ""),
                "purpose": visit.get("purpose"), "visit_date": visit.get("scheduled_for"),
                "check_in": visit.get("checked_in_at"), "check_out": visit.get("checked_out_at"),
                "retention_until": visit.get("retention_until"),
            }))
        return rows

    return []


def create_workspace_record(module: str, kind: str, values: dict, api_request):
    """Translate the familiar form fields into validated typed domain records."""
    def post(endpoint, body):
        return api_request("POST", BASE + endpoint + "/", json=body)

    if module == "library" and kind == "book":
        count = _integer(values.get("copies") or "1", "Number of physical copies", 1, 500)
        accession = values["accession"].strip()
        result = api_request("POST", BASE + "library-books/create_with_copies/", json={
            "book": {
                "reference": accession, "title": values["title"].strip(),
                "author": values.get("author", "").strip(), "isbn": values.get("isbn", "").strip(),
                "subject": values.get("category", "").strip(),
            },
            "copy_count": count,
            "barcode_prefix": accession,
        })
        return result["book"]

    if module == "library" and kind in {"loan", "reservation"}:
        books = _list(api_request, BASE + "library-books/")
        book = _need(_one(books, "reference", values.get("book_reference")), "Book accession was not found.")
        students = _list(api_request, "/api/students/")
        student = _one(students, "admission_number", values.get("borrower_id"))
        if kind == "loan":
            copies = _list(api_request, BASE + "library-copies/")
            copy = next((item for item in copies if str(item.get("book")) == str(book["id"]) and item.get("status") == "available"), None)
            _need(copy, "No available physical copy exists for this title.")
            body = {
                "reference": values.get("reference", "").strip(), "copy": copy["id"],
                "student": student["id"] if student else None,
                "borrower_name": "" if student else values.get("borrower_id", "").strip(),
                "issued_on": values.get("issued_on") or date.today().isoformat(),
                "due_on": values["due_on"],
            }
            return post("library-loans", body)
        _need(student, "A valid student admission number is required for a reservation.")
        return post("library-reservations", {
            "reference": values.get("reference", "").strip(), "book": book["id"],
            "student": student["id"], "requested_on": values.get("reserved_on") or date.today().isoformat(),
            "expires_on": values.get("expires_on") or None,
        })

    if module == "transport" and kind == "vehicle":
        return post("transport-vehicles", {
            "registration": values["registration"].strip(), "make_model": values.get("name", "").strip(),
            "vehicle_type": values.get("vehicle_type", "bus").strip().lower(),
            "capacity": _integer(values["capacity"], "Vehicle capacity"), "inspection_due_on": values.get("inspection_due") or None,
        })

    if module == "transport" and kind == "driver":
        staff = _list(api_request, "/api/staff/")
        person = _need(_one(staff, "employee_number", values.get("staff_code")), "Create the staff profile first, then register the driver against that employee number.")
        return post("transport-drivers", {
            "staff": person["id"], "licence_reference": values["licence_reference"].strip(),
            "contact_phone": values.get("phone", "").strip(),
            "licence_expires_on": values.get("licence_expires_on") or None,
        })

    if module == "transport" and kind == "route":
        vehicles = _list(api_request, BASE + "transport-vehicles/")
        vehicle = _need(_one(vehicles, "registration", values.get("vehicle_registration")), "Register the vehicle before assigning it to a route.")
        staff = _list(api_request, "/api/staff/")
        driver = _need(_one(staff, "employee_number", values.get("driver_employee_number")), "Register the route driver as a staff member first.")
        driver_profiles = _list(api_request, BASE + "transport-drivers/")
        driver_profile = _need(
            next((item for item in driver_profiles if str(item.get("staff")) == str(driver["id"]) and item.get("status") == "active"), None),
            "Register this employee as an active transport driver before assigning a route.",
        )
        expiry = driver_profile.get("licence_expires_on")
        if expiry and str(expiry) < date.today().isoformat():
            raise RuntimeError("This driver's licence has expired and cannot be assigned to a route.")
        stops = [name.strip() for name in values.get("stops", "").split(",") if name.strip()]
        if not stops:
            raise RuntimeError("Add at least one route stop in travel order.")
        return api_request("POST", BASE + "transport-routes/create_with_stops/", json={
            "route": {
                "reference": values.get("route_code", "").strip(), "code": values["route_code"].strip(),
                "name": values["name"].strip(), "vehicle": vehicle["id"],
                "driver": driver["id"], "starts_at": values.get("departure") or None,
                "capacity_override": _integer(values["capacity"], "Route capacity") if values.get("capacity") else None,
            },
            "stops": [{"name": name} for name in stops],
        })

    if module == "transport" and kind == "allocation":
        routes = _list(api_request, BASE + "transport-routes/")
        route = _need(_one(routes, "code", values.get("route_code")), "Route code was not found.")
        students = _list(api_request, "/api/students/")
        student = _need(_one(students, "admission_number", values.get("student_id")), "Student admission number was not found.")
        stops = _list(api_request, BASE + "transport-stops/")
        stop_name = values.get("pickup_stop", "").strip().casefold()
        stop = _need(next((item for item in stops if str(item.get("route")) == str(route["id"]) and item.get("name", "").casefold() == stop_name), None), "Choose a pickup stop that belongs to this route.")
        return post("transport-allocations", {
            "reference": values.get("reference", "").strip(), "route": route["id"],
            "student": student["id"], "pickup_stop": stop["id"] if stop else None,
            "starts_on": values.get("starts_on") or date.today().isoformat(),
        })

    if module == "facilities" and kind == "building":
        return post("facility-buildings", {
            "code": values["code"].strip(), "name": values["name"].strip(),
            "address": values.get("address", "").strip(),
        })

    if module == "facilities" and kind == "space":
        buildings = _list(api_request, BASE + "facility-buildings/")
        building = _need(_one(buildings, "name", values.get("building")), "Building name was not found. Create the building first.")
        return post("facility-spaces", {
            "code": values["code"].strip(), "name": values["name"].strip(),
            "building": values.get("building", "").strip(),
            "building_record": building["id"] if building else None,
            "space_type": values.get("space_type", "classroom").strip().lower(),
            "capacity": _integer(values["capacity"], "Space capacity") if values.get("capacity") else None,
        })

    if module == "facilities" and kind == "asset":
        spaces = _list(api_request, BASE + "facility-spaces/")
        space = _need(_one(spaces, "name", values.get("location")), "Facility space was not found.")
        return post("facility-assets", {
            "asset_tag": values["code"].strip(), "name": values["name"].strip(),
            "space": space["id"] if space else None,
            "condition": values.get("condition", "good").strip().lower().replace(" ", "_"),
        })

    if module == "transport" and kind == "inspection":
        vehicles = _list(api_request, BASE + "transport-vehicles/")
        vehicle = _need(_one(vehicles, "registration", values.get("registration")), "Vehicle registration was not found.")
        staff = _list(api_request, "/api/staff/")
        inspector = _one(staff, "employee_number", values.get("inspector_employee_number"))
        return post("transport-inspections", {
            "vehicle": vehicle["id"], "inspected_on": values["inspected_on"],
            "next_due_on": values.get("next_due") or None,
            "outcome": values.get("outcome", "pass").strip().lower(),
            "notes": values.get("notes", "").strip(),
            "inspector": inspector["id"] if inspector else None,
        })

    if module == "facilities" and kind == "maintenance":
        spaces = _list(api_request, BASE + "facility-spaces/")
        space = _need(_one(spaces, "name", values.get("location")), "Facility space was not found.")
        staff = _list(api_request, "/api/staff/")
        assignee = _need(_one(staff, "employee_number", values.get("assigned_to_employee_number")), "Assigned employee number was not found.")
        priority = values.get("priority", "normal").strip().lower()
        if priority == "medium":
            priority = "normal"
        return post("maintenance-work-orders", {
            "reference": values.get("ticket", "").strip(), "space": space["id"] if space else None,
            "title": values.get("description", "Maintenance request").strip()[:180],
            "description": values.get("description", "").strip(), "priority": priority,
            "assigned_to": assignee["id"], "due_on": values.get("due_on") or None,
        })

    if module == "facilities" and kind == "inspection":
        spaces = _list(api_request, BASE + "facility-spaces/")
        space = _need(_one(spaces, "name", values.get("location")), "Facility space was not found.")
        staff = _list(api_request, "/api/staff/")
        inspector = _need(_one(staff, "employee_number", values.get("inspector_employee_number")), "Inspector employee number was not found.")
        return post("facility-inspections", {
            "space": space["id"], "inspector": inspector["id"] if inspector else None,
            "scheduled_on": values["scheduled_on"], "notes": values.get("notes", "").strip(),
        })

    if module == "hr" and kind == "employee":
        staff = _list(api_request, "/api/staff/")
        if _one(staff, "employee_number", values.get("employee_number")):
            raise RuntimeError("That employee number is already registered.")
        departments = _list(api_request, "/api/departments/")
        department = _one(departments, "name", values.get("department")) or _one(departments, "code", values.get("department"))
        return api_request("POST", "/api/staff/", json={
            "employee_number": values["employee_number"].strip(),
            "full_name": values["full_name"].strip(), "job_title": values["job_title"].strip(),
            "email": values.get("email", "").strip(),
            "department": department.get("name") if department else values.get("department", "").strip(),
            "department_record": department["id"] if department else None,
        })

    if module == "hr" and kind in {"attendance", "leave"}:
        staff = _list(api_request, "/api/staff/")
        person = _need(_one(staff, "employee_number", values.get("employee_number")), "Employee number was not found.")
        if kind == "attendance":
            return post("staff-attendance", {
                "reference": values.get("reference", "").strip(), "staff": person["id"],
                "attendance_date": values["attendance_date"],
                "attendance_status": values.get("attendance_status", "present").strip().lower(),
                "check_in": values.get("check_in") or None, "check_out": values.get("check_out") or None,
            })
        return post("leave-requests", {
            "reference": values.get("reference", "").strip(), "staff": person["id"],
            "leave_type": values["leave_type"].strip().lower(),
            "starts_on": values["start_date"], "ends_on": values["end_date"],
            "reason": values.get("reason", "").strip(),
        })

    if module == "hr" and kind == "payroll":
        return post("payroll-runs", {
            "reference": values.get("reference", "").strip(),
            "period_starts_on": values["period_starts_on"],
            "period_ends_on": values["period_ends_on"],
        })

    if module == "hr" and kind == "payslip":
        staff = _list(api_request, "/api/staff/")
        person = _need(_one(staff, "employee_number", values.get("employee_number")), "Employee number was not found.")
        runs = _list(api_request, BASE + "payroll-runs/")
        run = _need(_one(runs, "reference", values.get("payroll_reference")), "Payroll reference was not found.")
        return post("payslips", {
            "reference": values.get("reference", "").strip(), "payroll_run": run["id"],
            "staff": person["id"], "base_pay": values["base_pay"],
            "allowances": values.get("allowances") or "0",
            "deductions": values.get("deductions") or "0",
        })

    if module == "inventory" and kind == "item":
        return post("inventory-items", {
            "reference": values.get("code", "").strip(), "sku": values["code"].strip(),
            "name": values["name"].strip(), "category": values.get("category", "").strip(),
            "unit": values.get("unit", "each").strip(), "reorder_level": values.get("reorder_level") or "0",
        })

    if module == "inventory" and kind == "movement":
        items = _list(api_request, BASE + "inventory-items/")
        item = _need(_one(items, "sku", values.get("item_code")), "Inventory item code was not found.")
        movement = values.get("movement_type", "received").strip().lower()
        direction = values.get("adjustment_direction", "increase").strip().lower()
        return post("inventory-movements", {
            "reference": values.get("reference", "").strip(), "item": item["id"],
            "movement_type": movement, "adjustment_direction": direction,
            "quantity": values["quantity"], "notes": values.get("destination", "").strip(),
        })

    if module == "procurement" and kind == "supplier":
        return post("suppliers", {
            "code": values["code"].strip(), "name": values["name"].strip(),
            "contact_name": values.get("contact", "").strip(), "email": values.get("email", "").strip(),
        })

    if module == "procurement" and kind == "request":
        staff = _list(api_request, "/api/staff/")
        person = _need(_one(staff, "employee_number", values.get("requested_by")), "Requesting employee number was not found.")
        departments = _list(api_request, "/api/departments/")
        department = _one(departments, "name", values.get("department")) or _one(departments, "code", values.get("department"))
        return post("purchase-requests", {
            "reference": values.get("reference", "").strip(), "requested_by": person["id"],
            "department": department["id"] if department else None,
            "title": values["title"].strip(), "justification": values["justification"].strip(),
            "needed_by": values.get("needed_by") or None,
        })

    if module == "procurement" and kind == "purchase_order":
        suppliers = _list(api_request, BASE + "suppliers/")
        supplier = _need(_one(suppliers, "code", values.get("supplier_code")), "Supplier code was not found.")
        requests = _list(api_request, BASE + "purchase-requests/")
        approved_request = _need(_one(requests, "reference", values.get("purchase_request_reference")), "Approved purchase request reference was not found.")
        if approved_request.get("status") != "approved":
            raise RuntimeError("A purchase order can only be created from an approved purchase request.")
        item = None
        if values.get("item_code"):
            items = _list(api_request, BASE + "inventory-items/")
            item = _need(_one(items, "sku", values.get("item_code")), "Purchase-order inventory item code was not found.")
        return api_request("POST", BASE + "purchase-orders/create_with_lines/", json={
            "reference": values["reference"].strip(), "supplier": supplier["id"],
            "purchase_request": approved_request["id"],
            "ordered_on": values.get("order_date") or date.today().isoformat(),
            "line": {
                "item": item["id"] if item else None,
                "description": values["description"].strip(),
                "quantity": values.get("quantity") or "1",
                "unit_price": values.get("unit_price") or "0",
            },
        })

    if module == "procurement" and kind == "goods_receipt":
        orders = _list(api_request, BASE + "purchase-orders/")
        order = _need(_one(orders, "reference", values.get("purchase_order_reference")), "Purchase-order reference was not found.")
        if order.get("status") not in {"issued", "partially_received"}:
            raise RuntimeError("Goods can only be received against an issued purchase order.")
        lines = _list(api_request, BASE + "purchase-order-lines/")
        inventory_items = _list(api_request, BASE + "inventory-items/")
        item_map = {str(item["id"]): item for item in inventory_items}
        description = values.get("line_description", "").strip().casefold()
        sku = values.get("item_code", "").strip().casefold()
        candidates = [
            line for line in lines
            if str(line.get("purchase_order")) == str(order["id"])
            and (
                str(line.get("description", "")).strip().casefold() == description
                or (sku and str(item_map.get(str(line.get("item")), {}).get("sku", "")).strip().casefold() == sku)
            )
        ]
        line = _need(candidates[0] if len(candidates) == 1 else None, "Match exactly one order line using its description or inventory SKU.")
        try:
            quantity = Decimal(str(values["quantity_received"]).strip())
        except (InvalidOperation, TypeError, ValueError):
            raise RuntimeError("Received quantity must be a valid decimal number.")
        if quantity <= 0 or Decimal(str(line.get("received_quantity", "0"))) + quantity > Decimal(str(line["quantity"])):
            raise RuntimeError("Received quantity must be positive and cannot exceed the outstanding order quantity.")
        return api_request("POST", BASE + f"purchase-orders/{order['id']}/receive/", json={
            "reference": values["reference"].strip(),
            "received_on": values.get("received_on") or date.today().isoformat(),
            "delivery_note": values.get("delivery_note", "").strip(),
            "lines": [{"purchase_order_line": line["id"], "quantity_received": str(quantity)}],
        })

    if module == "visitors" and kind == "visitor":
        return post("visitor-profiles", {
            "reference": values.get("reference", "").strip(), "full_name": values["full_name"].strip(),
            "organisation": values.get("organisation", "").strip(), "phone": values.get("contact", "").strip(),
        })

    if module == "visitors" and kind == "visit":
        visitors = _list(api_request, BASE + "visitor-profiles/")
        visitor = _need(_one(visitors, "reference", values.get("visitor_reference")), "Visitor reference was not found.")
        staff = _list(api_request, "/api/staff/")
        host = _need(_one(staff, "employee_number", values.get("host")), "Host employee number was not found.")
        return post("visitor-visits", {
            "reference": values.get("reference", "").strip(), "visitor": visitor["id"],
            "host": host["id"] if host else None, "purpose": values["purpose"].strip(),
            "scheduled_for": values.get("scheduled_for") or None,
            "retention_until": values["retention_until"],
        })

    raise RuntimeError(f"No typed workflow is configured for {module}/{kind} yet.")


def load_workspace_history(module: str, record: dict, api_request) -> list[dict]:
    """Fetch the audit trail for one record through its tenant-scoped detail route."""
    endpoints = {
        "library": {
            "book": "library-books", "copy": "library-copies",
            "loan": "library-loans", "reservation": "library-reservations",
        },
        "transport": {
            "vehicle": "transport-vehicles", "driver": "transport-drivers",
            "route": "transport-routes", "allocation": "transport-allocations",
            "inspection": "transport-inspections",
        },
        "facilities": {
            "building": "facility-buildings", "space": "facility-spaces",
            "asset": "facility-assets", "maintenance": "maintenance-work-orders",
            "inspection": "facility-inspections",
        },
        "settings": {"building": "facility-buildings", "space": "facility-spaces"},
        "hr": {
            "employee": None, "attendance": "staff-attendance", "leave": "leave-requests",
            "payroll": "payroll-runs", "payslip": "payslips",
        },
        "inventory": {"item": "inventory-items", "movement": "inventory-movements"},
        "procurement": {
            "supplier": "suppliers", "request": "purchase-requests",
            "purchase_order": "purchase-orders", "goods_receipt": "goods-receipts",
        },
        "visitors": {"visitor": "visitor-profiles", "visit": "visitor-visits"},
    }
    endpoint = endpoints.get(module, {}).get(record.get("record_type"))
    if not endpoint:
        return []
    result = api_request("GET", BASE + f"{endpoint}/{record['id']}/history/")
    return result if isinstance(result, list) else []


def transition_workspace_record(module: str, record: dict, action: str, api_request, decision: str = ""):
    """Perform a named, server-validated lifecycle action; never PATCH arbitrary status."""
    kind = record.get("record_type")
    record_id = record.get("id")
    endpoint = None
    body = {}
    if module == "library" and kind == "loan" and action == "return":
        endpoint = f"library-loans/{record_id}/return/"
    elif module == "library" and kind == "loan" and action == "renew":
        endpoint = f"library-loans/{record_id}/renew/"
    elif module == "library" and kind == "reservation" and action in {"fulfil", "issue", "cancel", "expire"}:
        endpoint = f"library-reservations/{record_id}/{action}/"
    elif module == "library" and kind == "copy" and action in {"send_to_repair", "mark_lost", "restore_available", "verify"}:
        endpoint = f"library-copies/{record_id}/{action}/"
    elif module == "transport" and kind == "allocation":
        endpoint = f"transport-allocations/{record_id}/transition/"
        body = {"status": action}
    elif module == "facilities" and kind == "maintenance":
        endpoint = f"maintenance-work-orders/{record_id}/transition/"
        body = {"status": action}
    elif module == "facilities" and kind == "inspection" and action == "complete":
        endpoint = f"facility-inspections/{record_id}/complete/"
        body = {"outcome": decision}
    elif module == "hr" and kind == "leave":
        endpoint = f"leave-requests/{record_id}/review/"
        body = {"decision": decision}
    elif module == "hr" and kind == "payroll":
        endpoint = f"payroll-runs/{record_id}/transition/"
        body = {"action": action}
    elif module == "hr" and kind == "attendance" and action == "clock_out":
        endpoint = f"staff-attendance/{record_id}/clock_out/"
    elif module == "procurement" and kind == "request":
        endpoint = f"purchase-requests/{record_id}/{action}/"
        body = {"decision": decision} if action == "review" else {}
    elif module == "procurement" and kind == "purchase_order" and action == "issue":
        endpoint = f"purchase-orders/{record_id}/issue/"
    elif module == "visitors" and kind == "visit" and action in {"check_in", "check_out"}:
        endpoint = f"visitor-visits/{record_id}/{action}/"
    elif module == "visitors" and kind == "visitor" and action == "anonymise":
        endpoint = f"visitor-profiles/{record_id}/anonymise/"
    else:
        raise RuntimeError("This action is not available for the selected record.")
    return api_request("POST", BASE + endpoint, json=body)
