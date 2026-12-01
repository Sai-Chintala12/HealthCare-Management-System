def test_patient_can_download_pdf_with_visits(client, world, add_visit):
    add_visit(world.pat.id, world.a.id, world.a.user_id, "Flu", "Cold")
    r = client.get("/api/record/pdf", headers=world.ph)
    assert r.status_code == 200
    assert r.data[:4] == b"%PDF"