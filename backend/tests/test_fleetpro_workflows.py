from datetime import date, timedelta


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

    # Removed feature endpoints must not be exposed
    assert client.get("/api/bookings", headers=headers).status_code == 404
    assert client.get("/api/payments", headers=headers).status_code == 404
    assert client.get("/api/pnl", headers=headers).status_code == 404
    assert client.get("/api/customers", headers=headers).status_code == 404
    assert client.get("/api/expenses", headers=headers).status_code == 404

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

    # Verify driver details endpoint works without trips
    d_det = client.get(f"/api/drivers/{driver_ids[0]}", headers=headers)
    assert d_det.status_code == 200
    assert "completed_trips" not in d_det.json()

    # 3. Fuel records: 25L * 100 = 2500 and 10L * 100 = 1000 -> total 3500
    f1 = client.post(
        "/api/fuel",
        headers=headers,
        json={
            "vehicle_id": v1["id"],
            "fuel_date": today.isoformat(),
            "fuel_type": "Diesel",
            "litres": 25,
            "price_per_litre": 100,
            "odometer": 15350,
        },
    )
    assert f1.status_code == 201
    assert f1.json()["total_amount"] == 2500.0

    f2 = client.post(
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
    assert f2.status_code == 201
    assert f2.json()["total_amount"] == 1000.0

    # 5. Maintenance: Labour 1000 + Parts 2000 + Other 500 = 3500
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
    assert (
        client.put(
            f"/api/maintenance/{m_res.json()['id']}",
            headers=headers,
            json={"status": "Completed", "mark_vehicle_available": True},
        ).status_code
        == 200
    )

    # 6. Driver Advances + All 4 Salary Calculations + Multiple Salary Payments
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
    sp1 = client.post(
        f"/api/salaries/{s_monthly['id']}/payments",
        headers=headers,
        json={"amount": 10000, "payment_date": today.isoformat(), "payment_method": "Bank Transfer"},
    )
    assert sp1.status_code == 201
    sp2 = client.post(
        f"/api/salaries/{s_monthly['id']}/payments",
        headers=headers,
        json={"amount": 4000, "payment_date": today.isoformat(), "payment_method": "UPI"},
    )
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

    # Per Trip: manual eligible_trips = 2 * 1200 = 2400
    s_pertrip = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[2], "salary_month": ym, "eligible_trips": 2},
    ).json()
    assert s_pertrip["eligible_trips"] == 2
    assert s_pertrip["gross_earned"] == 2400.0

    # Hybrid: 10000 base + 1000 trip allowance = 11000
    s_hybrid = client.post(
        "/api/salaries/calculate",
        headers=headers,
        json={"driver_id": driver_ids[3], "salary_month": ym, "trip_allowance": 1000},
    ).json()
    assert s_hybrid["gross_earned"] == 11000.0

    # 7. Verify Vehicle details & expense summary
    v_det = client.get(f"/api/vehicles/{v1['id']}", headers=headers).json()
    assert v_det["expense_summary"]["fuel_cost"] == 3500.0
    assert v_det["expense_summary"]["maintenance_cost"] == 3500.0
    assert v_det["expense_summary"]["total_expenses"] == 7000.0

    # 8. Verify PDF, Excel, CSV exports + Salary Receipt + DB Backup + single all-in-one Fleet Report
    assert client.get(f"/api/salaries/{s_monthly['id']}/receipt", headers=headers).headers["content-type"] == "application/pdf"
    assert client.get("/api/reports/fleet_summary/export?format=pdf", headers=headers).headers["content-type"] == "application/pdf"
    assert "spreadsheetml" in client.get("/api/reports/fleet_summary/export?format=excel", headers=headers).headers["content-type"]
    assert "text/csv" in client.get("/api/reports/fleet_summary/export?format=csv", headers=headers).headers["content-type"]
    assert client.get("/api/settings/backup", headers=headers).headers["content-type"] == "application/zip"

    catalog = client.get("/api/reports/catalog", headers=headers).json()
    assert len(catalog) == 1
    assert catalog[0]["id"] == "fleet_summary"
    r_res = client.get("/api/reports/fleet_summary?period=this_month", headers=headers)
    assert r_res.status_code == 200
    sections_in_report = {row[0] for row in r_res.json()["rows"]}
    assert sections_in_report == {"Vehicle", "Driver", "Fuel", "Maintenance", "Salary"}

    # 9. Verify Notifications & Dashboard
    notifs = client.get("/api/notifications", headers=headers).json()["notifications"]
    categories = {n["category"] for n in notifs}
    assert "Vehicle Document" in categories
    assert "Driver Licence" in categories
    assert "Salary Pending" in categories
    assert "Payment Pending" not in categories

    dash = client.get("/api/dashboard?period=this_month", headers=headers).json()
    assert dash["kpis"]["total_vehicles"] == 1
    assert "total_customers" not in dash["kpis"]
    assert "total_business_expenses" not in dash["kpis"]
    assert dash["kpis"]["total_fuel_expense"] == 3500.0
    assert dash["kpis"]["total_maintenance_expense"] == 3500.0
    # Gross salaries: 18500 + 14000 + 2400 + 11000 = 45900
    assert dash["kpis"]["total_driver_salaries"] == 45900.0
    # Pending: 2500 + 14000 + 2400 + 11000 = 29900
    assert dash["kpis"]["pending_driver_salaries"] == 29900.0

    # 10. Verify deletion for Vehicles and Salaries
    v_temp = client.post(
        "/api/vehicles",
        headers=headers,
        json={
            "registration_number": "TN09ZZ9999",
            "vehicle_name": "Temp Sedan",
            "brand": "Maruti",
            "model": "Dzire",
            "vehicle_type": "Sedan",
            "manufacturing_year": 2024,
        },
    ).json()
    assert client.delete(f"/api/vehicles/{v_temp['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/vehicles/{v1['id']}", headers=headers).status_code == 200

    assert client.delete(f"/api/salaries/{s_daily['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/salaries/{s_monthly['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/salaries/advances/{adv_res.json()['id']}", headers=headers).status_code == 200
    adv_temp = client.post(
        "/api/salaries/advances",
        headers=headers,
        json={"driver_id": driver_ids[1], "advance_date": today.isoformat(), "amount": 500, "payment_method": "Cash"},
    ).json()
    assert client.delete(f"/api/salaries/advances/{adv_temp['id']}", headers=headers).status_code == 200
