from datetime import date, datetime, timedelta, timezone


def test_complete_fleetpro_business_workflows(client):
    today = date.today()
    ym = today.strftime("%Y-%m")

    # 0. Setup status & owner initialization (and verify public signup disabled afterwards)
    res = client.get("/api/auth/setup-status")
    assert res.status_code == 200
    assert res.json()["needs_setup"] is True

    res = client.post(
        "/api/auth/setup",
        json={
            "full_name": "Rajesh Kumar",
            "username": "owner",
            "email": "rajesh@fleetpro.in",
            "phone": "+91 9876543210",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Second setup call must be blocked (no public registration)
    dup_setup = client.post(
        "/api/auth/setup",
        json={
            "full_name": "Hacker",
            "username": "hacker",
            "email": "hacker@evil.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_setup.status_code == 403

    # Unauthenticated access must fail
    assert client.get("/api/vehicles").status_code == 401

    # 1. Register vehicles (one with expiring insurance for notification test)
    v1_res = client.post(
        "/api/vehicles",
        headers=headers,
        json={
            "registration_number": "TN01AB1234",
            "vehicle_name": "Toyota Innova Crysta",
            "brand": "Toyota",
            "model": "Innova Crysta",
            "vehicle_type": "SUV",
            "manufacturing_year": 2023,
            "purchase_price": 2400000,
            "current_odometer": 15000,
            "insurance_expiry": (today + timedelta(days=5)).isoformat(),
            "next_service_date": (today + timedelta(days=10)).isoformat(),
            "next_service_km": 15600,
            "status": "Available",
            "finance": {
                "salvage_value": 480000,
                "useful_life_years": 8,
                "has_loan": True,
                "loan_lender": "HDFC Bank",
                "emi_amount": 32000,
                "emi_due_day": min(today.day + 2, 28),
            },
        },
    )
    assert v1_res.status_code == 201
    v1 = v1_res.json()
    assert v1["vehicle_code"] == "VEH-001"
    # Monthly depreciation = (2400000 - 480000) / (8 * 12) = 20000.00
    assert v1["finance"]["monthly_depreciation"] == 20000.0

    # 2. Register 4 drivers covering Monthly, Daily, Per Trip, Hybrid
    drivers_payloads = [
        ("Arun Kumar", "9800000001", "TN01DL0001", "Monthly", 18000, 0, 0, today + timedelta(days=6)),
        ("Bala Murugan", "9800000002", "TN01DL0002", "Daily", 0, 700, 0, today + timedelta(days=180)),
        ("Chandra Sekar", "9800000003", "TN01DL0003", "Per Trip", 0, 0, 1200, today + timedelta(days=180)),
        ("Dinesh Babu", "9800000004", "TN01DL0004", "Hybrid", 10000, 0, 500, today + timedelta(days=180)),
    ]
    driver_ids = []
    for name, phone, lic, stype, base, daily, per_trip, lic_exp in drivers_payloads:
        r = client.post(
            "/api/drivers",
            headers=headers,
            json={
                "full_name": name,
                "phone": phone,
                "licence_number": lic,
                "licence_expiry_date": lic_exp.isoformat(),
                "joining_date": "2025-01-01",
                "salary_type": stype,
                "base_salary": base,
                "daily_rate": daily,
                "per_trip_rate": per_trip,
                "status": "Active",
            },
        )
        assert r.status_code == 201
        driver_ids.append(r.json()["id"])

    # 3. Create customer & verify duplicate phone prevention
    c1_res = client.post(
        "/api/customers",
        headers=headers,
        json={"name": "Meenakshi Travels Client", "phone": "+91 9988776655", "email": "client@example.com"},
    )
    assert c1_res.status_code == 201
    c1 = c1_res.json()

    dup_cust = client.post(
        "/api/customers",
        headers=headers,
        json={"name": "Duplicate Phone", "phone": "9988776655"},
    )
    assert dup_cust.status_code == 409

    # 4 & 5. Create booking with advance, test overlap protection, assign vehicle & driver
    pickup_dt = datetime.now(timezone.utc) - timedelta(hours=4)
    return_dt = datetime.now(timezone.utc) + timedelta(hours=4)
    b1_res = client.post(
        "/api/bookings",
        headers=headers,
        json={
            "customer_id": c1["id"],
            "pickup_location": "Chennai",
            "destination": "Pondicherry",
            "pickup_datetime": pickup_dt.isoformat(),
            "return_datetime": return_dt.isoformat(),
            "trip_type": "Round Trip",
            "estimated_km": 320,
            "estimated_amount": 10000,
            "advance_received": 2000,
            "advance_payment_method": "UPI",
        },
    )
    assert b1_res.status_code == 201
    b1 = b1_res.json()

    assign_res = client.post(
        f"/api/bookings/{b1['id']}/assign",
        headers=headers,
        json={"vehicle_id": v1["id"], "driver_id": driver_ids[2]},  # Per Trip driver
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["status"] == "Vehicle Assigned"

    # Overlapping booking for same vehicle or driver must return 409
    overlap_res = client.post(
        "/api/bookings",
        headers=headers,
        json={
            "customer_id": c1["id"],
            "vehicle_id": v1["id"],
            "driver_id": driver_ids[0],
            "pickup_location": "Chennai",
            "destination": "Vellore",
            "pickup_datetime": pickup_dt.isoformat(),
            "return_datetime": return_dt.isoformat(),
            "trip_type": "Outstation",
            "estimated_km": 200,
            "estimated_amount": 5000,
        },
    )
    assert overlap_res.status_code == 409

    # Cancelled booking must NOT generate revenue
    b_cancel_res = client.post(
        "/api/bookings",
        headers=headers,
        json={
            "customer_id": c1["id"],
            "pickup_location": "Chennai",
            "destination": "Madurai",
            "pickup_datetime": (pickup_dt + timedelta(days=5)).isoformat(),
            "return_datetime": (return_dt + timedelta(days=6)).isoformat(),
            "trip_type": "Multi-Day Tour",
            "estimated_km": 900,
            "estimated_amount": 25000,
        },
    )
    assert b_cancel_res.status_code == 201
    assert client.post(f"/api/bookings/{b_cancel_res.json()['id']}/cancel", headers=headers, json={"reason": "Client changed plan"}).status_code == 200

    # 6. Start & complete trip
    start_res = client.post(f"/api/bookings/{b1['id']}/start", headers=headers, json={"starting_km": 15000})
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "In Progress"

    comp_res = client.post(
        f"/api/bookings/{b1['id']}/complete",
        headers=headers,
        json={
            "starting_km": 15000,
            "ending_km": 15350,
            "actual_trip_amount": 12000,
            "fuel_expenses": 2500,
            "toll_expenses": 400,
            "parking_expenses": 100,
            "driver_allowance": 500,
            "other_expenses": 0,
            "customer_payment": 5000,
            "payment_method": "Cash",
        },
    )
    assert comp_res.status_code == 200
    completed = comp_res.json()
    trip_id = completed["trip"]["id"]
    assert completed["trip"]["total_distance_km"] == 350
    assert completed["trip"]["direct_expenses_total"] == 3500.0
    assert completed["trip"]["trip_contribution"] == 8500.0
    # Advance 2000 + Completion payment 5000 = 7000 received; remaining = 5000
    assert completed["trip"]["amount_received"] == 7000.0
    assert completed["trip"]["remaining_balance"] == 5000.0
    assert completed["trip"]["payment_status"] == "Partially Paid"

    # 7. Record partial final payment (2000 now, leaving 3000 pending for notification check)
    pay2 = client.post(
        "/api/payments",
        headers=headers,
        json={"trip_id": trip_id, "booking_id": b1["id"], "amount": 2000, "payment_method": "UPI"},
    )
    assert pay2.status_code == 201
    assert pay2.json()["remaining_balance"] == 3000.0

    # 8. Fuel records:
    # A) Fuel linked to trip_id -> automatically flagged included_in_trip_expense=True so NOT double-counted!
    f_linked = client.post(
        "/api/fuel",
        headers=headers,
        json={
            "vehicle_id": v1["id"],
            "trip_id": trip_id,
            "fuel_date": today.isoformat(),
            "fuel_type": "Diesel",
            "litres": 25,
            "price_per_litre": 100,
            "odometer": 15350,
            "included_in_trip_expense": False,
        },
    )
    assert f_linked.status_code == 201
    assert f_linked.json()["included_in_trip_expense"] is True

    # B) Standalone fuel record: 10L * 100 = 1000 (should add 1000 to Fuel Cost)
    f_standalone = client.post(
        "/api/fuel",
        headers=headers,
        json={
            "vehicle_id": v1["id"],
            "fuel_date": today.isoformat(),
            "fuel_type": "Diesel",
            "litres": 10,
            "price_per_litre": 100,
            "odometer": 15500,
        },
    )
    assert f_standalone.status_code == 201
    assert f_standalone.json()["total_amount"] == 1000.0

    # 9. Maintenance: Labour 1000 + Parts 2000 + Other 500 = 3500
    m_res = client.post(
        "/api/maintenance",
        headers=headers,
        json={
            "vehicle_id": v1["id"],
            "service_date": today.isoformat(),
            "odometer": 15500,
            "category": "Engine Oil",
            "description": "Routine oil change",
            "labour_cost": 1000,
            "parts_cost": 2000,
            "other_cost": 500,
            "status": "In Progress",
            "mark_vehicle_under_maintenance": True,
        },
    )
    assert m_res.status_code == 201
    assert m_res.json()["total_cost"] == 3500.0
    assert client.put(f"/api/maintenance/{m_res.json()['id']}", headers=headers, json={"status": "Completed", "mark_vehicle_available": True}).status_code == 200

    # 10, 11, 12. Driver Advances + All 4 Salary Calculations + Multiple Salary Payments
    # Advance of 2000 to Monthly driver (driver_ids[0])
    adv_res = client.post(
        "/api/salaries/advances",
        headers=headers,
        json={"driver_id": driver_ids[0], "advance_date": today.isoformat(), "amount": 2000, "payment_method": "Cash"},
    )
    assert adv_res.status_code == 201

    # Monthly: 18000 + 1000 bonus - 500 deductions = 18500 gross; minus 2000 advance = 16500 net payable
    s_monthly = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[0], "salary_month": ym, "bonus": 1000, "deductions": 500},
    ).json()
    assert s_monthly["gross_earned"] == 18500.0
    assert s_monthly["advance_adjustment"] == 2000.0
    assert s_monthly["net_payable"] == 16500.0

    # Multiple salary payments: 10000 then 4000 (2500 left pending)
    sp1 = client.post(f"/api/salaries/{s_monthly['id']}/payments", headers=headers, json={"amount": 10000, "payment_date": today.isoformat(), "payment_method": "Bank Transfer"})
    assert sp1.status_code == 201
    sp2 = client.post(f"/api/salaries/{s_monthly['id']}/payments", headers=headers, json={"amount": 4000, "payment_date": today.isoformat(), "payment_method": "UPI"})
    assert sp2.status_code == 201
    assert sp2.json()["paid_amount"] == 14000.0
    assert sp2.json()["pending_amount"] == 2500.0

    # Daily: 20 days * 700 = 14000
    s_daily = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[1], "salary_month": ym, "working_days": 20},
    ).json()
    assert s_daily["gross_earned"] == 14000.0

    # Per Trip: driver_ids[2] completed 1 trip * 1200 = 1200
    s_pertrip = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[2], "salary_month": ym},
    ).json()
    assert s_pertrip["eligible_trips"] == 1
    assert s_pertrip["gross_earned"] == 1200.0

    # Hybrid: 10000 base + 1000 trip allowance = 11000
    s_hybrid = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[3], "salary_month": ym, "trip_allowance": 1000},
    ).json()
    assert s_hybrid["gross_earned"] == 11000.0

    # Business expenses: Office Rent (operating) = 5000, Loan Interest (operating) = 4000, Loan Principal (cash flow only!) = 15000
    assert client.post("/api/expenses", headers=headers, json={"expense_date": today.isoformat(), "category": "Office Rent", "description": "Office rent", "amount": 5000}).status_code == 201
    assert client.post("/api/expenses", headers=headers, json={"expense_date": today.isoformat(), "category": "Loan Interest", "description": "Vehicle loan interest", "amount": 4000, "vehicle_id": v1["id"]}).status_code == 201
    assert client.post("/api/expenses", headers=headers, json={"expense_date": today.isoformat(), "category": "Loan Principal", "description": "Vehicle loan principal", "amount": 15000, "vehicle_id": v1["id"]}).status_code == 201

    # 13 & 14. Verify P&L and Vehicle-wise Profit (NO double counting!)
    pnl = client.get("/api/pnl?period=this_month", headers=headers).json()["summary"]
    # Revenue: ONLY completed trip actual_trip_amount = 12000 (advances & partial payments NOT duplicated; cancelled NOT counted)
    assert pnl["total_revenue"] == 12000.0
    # Fuel: Trip direct fuel (2500) + standalone fuel (1000) = 3500 (linked fuel record NOT counted twice!)
    assert pnl["breakdown"]["fuel_cost"] == 3500.0
    # Trip other direct expenses: Toll (400) + Parking (100) + Allowance (500) = 1000
    assert pnl["breakdown"]["trip_direct_other"] == 1000.0
    # Maintenance: 3500
    assert pnl["breakdown"]["maintenance_cost"] == 3500.0
    # Salaries (gross earned): 18500 + 14000 + 1200 + 11000 = 44700
    assert pnl["breakdown"]["driver_salary"] == 44700.0
    # Loan Interest: 4000; Other operating: 5000; Depreciation: 20000; Loan Principal (15000) EXCLUDED from operating expenses!
    assert pnl["breakdown"]["loan_interest"] == 4000.0
    assert pnl["breakdown"]["other_business_expenses"] == 5000.0
    assert pnl["breakdown"]["depreciation"] == 20000.0
    assert pnl["cash_flow"]["loan_principal_repayment"] == 15000.0
    # Cash inflow = 2000 (advance) + 5000 (completion) + 2000 (partial) = 9000
    assert pnl["cash_flow"]["cash_inflow"] == 9000.0

    # Vehicle breakdown check
    vb = pnl["vehicle_breakdown"][0]
    assert vb["revenue"] == 12000.0
    assert vb["fuel_cost"] == 3500.0
    assert vb["maintenance_cost"] == 3500.0

    # 15. Verify PDF, Excel, CSV exports + Invoice + Payment Receipt + Salary Receipt + DB Backup
    assert client.get(f"/api/trips/{trip_id}/invoice", headers=headers).headers["content-type"] == "application/pdf"
    assert client.get(f"/api/payments/{pay2.json()['id']}/receipt", headers=headers).headers["content-type"] == "application/pdf"
    assert client.get(f"/api/salaries/{s_monthly['id']}/receipt", headers=headers).headers["content-type"] == "application/pdf"
    assert client.get("/api/reports/profit_loss/export?format=pdf", headers=headers).headers["content-type"] == "application/pdf"
    assert "spreadsheetml" in client.get("/api/reports/vehicle_profit/export?format=excel", headers=headers).headers["content-type"]
    assert "text/csv" in client.get("/api/reports/trip_history/export?format=csv", headers=headers).headers["content-type"]
    assert client.get("/api/settings/backup", headers=headers).headers["content-type"] == "application/zip"

    # 16. Verify Notifications & Dashboard
    notifs = client.get("/api/notifications", headers=headers).json()["notifications"]
    categories = {n["category"] for n in notifs}
    assert "Vehicle Document" in categories  # Expiring insurance in 5 days
    assert "Driver Licence" in categories    # Expiring licence in 6 days
    assert "Payment Pending" in categories   # Customer owes 3000
    assert "Salary Pending" in categories    # Monthly driver pending 2500

    dash = client.get("/api/dashboard?period=this_month", headers=headers).json()
    assert dash["kpis"]["total_vehicles"] == 1
    assert dash["kpis"]["total_revenue"] == 12000.0
    assert dash["kpis"]["pending_customer_payments"] == 3000.0
    # Monthly pending (2500) + Daily (14000) + Per Trip (1200) + Hybrid (11000) = 28700.0
    assert dash["kpis"]["pending_driver_salaries"] == 28700.0

    # Verify all 13 reports return 200 OK
    catalog = client.get("/api/reports/catalog", headers=headers).json()
    assert len(catalog) == 13
    for item in catalog:
        r_res = client.get(f"/api/reports/{item['id']}?period=this_month", headers=headers)
        assert r_res.status_code == 200

    # Verify auditable financial adjustment updates P&L and logs audit entry
    adj = client.post(
        "/api/pnl/adjustments",
        headers=headers,
        json={
            "adjustment_date": today.isoformat(),
            "adjustment_type": "revenue_credit",
            "amount": 500,
            "vehicle_id": v1["id"],
            "reason": "Extra waiting charge agreed post-trip",
        },
    )
    assert adj.status_code == 201
    pnl_after = client.get("/api/pnl?period=this_month", headers=headers).json()["summary"]
    assert pnl_after["total_revenue"] == 12500.0
