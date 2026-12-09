from conftest import register_and_login


def _headers(client, email):
    data = register_and_login(client, email)
    return {"Authorization": f"Bearer {data['access_token']}"}


def test_exam_update_and_delete(client):
    headers = _headers(client, "x1@example.com")
    exam = client.post("/exams", json={"title": "Analisi", "subject": "Matematica", "exam_date": "2026-09-01", "status": "planned"}, headers=headers).json()

    updated = client.patch(f"/exams/{exam['id']}", json={"status": "passed", "location": "Aula 1"}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["status"] == "passed" and updated.json()["location"] == "Aula 1"

    assert client.delete(f"/exams/{exam['id']}", headers=headers).status_code == 204
    assert client.get("/exams", headers=headers).json() == []


def test_exam_update_isolation(client):
    headers = _headers(client, "x2@example.com")
    other = _headers(client, "x3@example.com")
    exam = client.post("/exams", json={"title": "Fisica", "subject": "Fisica", "exam_date": "2026-09-02", "status": "planned"}, headers=headers).json()
    assert client.patch(f"/exams/{exam['id']}", json={"status": "passed"}, headers=other).status_code == 404
    assert client.delete(f"/exams/{exam['id']}", headers=other).status_code == 404


def test_exam_without_date(client):
    headers = _headers(client, "x4@example.com")
    dated = client.post("/exams", json={"title": "A", "subject": "A", "exam_date": "2099-01-01"}, headers=headers).json()
    undated = client.post("/exams", json={"title": "Tecnologie web", "subject": "Tecnologie web", "cfu": 6}, headers=headers)
    assert undated.status_code == 201 and undated.json()["exam_date"] is None
    assert [e["title"] for e in client.get("/exams", headers=headers).json()] == ["A", "Tecnologie web"]
    assert client.put(f"/plan/exams/{undated.json()['id']}", json={}, headers=headers).json()["detail"] == "no_date"
    assert client.get("/stats/summary", headers=headers).status_code == 200
    token = client.post("/calendar-feed", headers=headers).json()["token"]
    assert "Tecnologie web" not in client.get(f"/calendar/{token}.ics").text
    # Fissata la data più tardi: torna un esame normale.
    assert client.patch(f"/exams/{undated.json()['id']}", json={"exam_date": "2099-02-01"}, headers=headers).json()["exam_date"] == "2099-02-01"
    assert dated["exam_date"] == "2099-01-01"


def test_exam_attempts_keep_history(client):
    h = _headers(client, "att1@example.com")
    exam = client.post("/exams", json={"title": "Analisi", "subject": "Analisi", "exam_date": "2026-06-10", "exam_time": "09:00"}, headers=h).json()
    after = client.post(f"/exams/{exam['id']}/attempts", json={"outcome": "failed"}, headers=h)
    assert after.status_code == 201
    body = after.json()
    assert (body["status"], body["exam_date"], body["exam_time"]) == ("planned", None, None)
    assert [(a["exam_date"], a["outcome"]) for a in body["attempts"]] == [("2026-06-10", "failed")]
    # Senza data non c'è un appello da registrare.
    assert client.post(f"/exams/{exam['id']}/attempts", json={"outcome": "failed"}, headers=h).status_code == 422
    assert client.post(f"/exams/{exam['id']}/attempts", json={"outcome": "passed"}, headers=h).status_code == 422
    other = _headers(client, "att2@example.com")
    assert client.post(f"/exams/{exam['id']}/attempts", json={"outcome": "failed"}, headers=other).status_code == 404
    assert client.delete(f"/exams/{exam['id']}", headers=h).status_code == 204


def test_exam_without_grade(client):
    headers = _headers(client, "x5@example.com")
    internship = client.post("/exams", json={"title": "Tirocinio", "subject": "Tirocinio", "cfu": 5, "graded": False}, headers=headers)
    assert internship.status_code == 201 and internship.json()["graded"] is False
    assert client.post("/exams", json={"title": "Analisi", "subject": "Analisi"}, headers=headers).json()["graded"] is True
    # Senza voto resta senza voto: superata sì, voto no.
    exam_id = internship.json()["id"]
    assert client.patch(f"/exams/{exam_id}", json={"status": "passed", "grade": 28}, headers=headers).status_code == 422
    assert client.patch(f"/exams/{exam_id}", json={"status": "passed"}, headers=headers).json()["status"] == "passed"
    assert client.post("/exams", json={"title": "B", "subject": "B", "graded": False, "grade": 25}, headers=headers).status_code == 422
