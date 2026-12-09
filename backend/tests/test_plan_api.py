"""Tabella di marcia via API: preferenze, avvio dell'esame, oggi, chiusura della sessione, scelte."""
from datetime import date, timedelta

from conftest import register_and_login


def _headers(client, email):
    return {"Authorization": f"Bearer {register_and_login(client, email)['access_token']}"}


def _day(n):
    return (date.today() + timedelta(days=n)).isoformat()


def _subject_with_index(client, h, name="Basi di dati"):
    s = client.post("/subjects", json={"name": name}, headers=h).json()
    text = "Cap. 1 Modello relazionale pp. 1-20\nCap. 2 Algebra relazionale pp. 21-45\nEsercizi SQL (10 esercizi)\nTemi d'esame (3 temi)"
    topics = client.post(f"/subjects/{s['id']}/topics/import", json={"text": text}, headers=h).json()
    return s, topics


def test_import_index_and_course_order(client):
    h = _headers(client, "road1@example.com")
    s, topics = _subject_with_index(client, h)
    assert [(t["title"], t["kind"], t["size"], t["size_unit"], t["page_from"]) for t in topics] == [
        ("Cap. 1 Modello relazionale", "theory", 20, "pages", 1), ("Cap. 2 Algebra relazionale", "theory", 25, "pages", 21),
        ("Esercizi SQL", "exercises", 10, "exercises", None), ("Temi d'esame", "past_exam", 3, "papers", None)]
    assert [t["position"] for t in topics] == [0, 1, 2, 3]
    # Un argomento aggiunto a mano va in coda; spostarlo cambia l'ordine restituito.
    extra = client.post(f"/subjects/{s['id']}/topics", json={"title": "Cap. 0 Introduzione", "size": 8, "size_unit": "pages"}, headers=h).json()
    assert extra["position"] == 4
    client.patch(f"/topics/{extra['id']}", json={"position": 0}, headers=h)
    client.patch(f"/topics/{topics[0]['id']}", json={"position": 4}, headers=h)
    order = [t["title"] for t in next(x for x in client.get("/subjects", headers=h).json() if x["id"] == s["id"])["topics"]]
    assert order[0] == "Cap. 0 Introduzione"
    assert client.post(f"/subjects/{s['id']}/topics/import", json={"text": "  \n "}, headers=h).status_code == 422


def test_editing_material_refreshes_today(client):
    # Il suggerimento di oggi è congelato, ma se cambiano le pagine di un argomento si ricalcola subito.
    h = _headers(client, "road-edit@example.com")
    s, topics = _subject_with_index(client, h)
    exam = client.post("/exams", json={"title": "Basi di dati", "subject": "Basi di dati", "exam_date": _day(30)}, headers=h).json()
    client.put(f"/plan/exams/{exam['id']}", json={}, headers=h)
    first = lambda: next(seg for seg in client.get("/plan/today", headers=h).json()["day"]["recommended"][0]["segments"]
                         if seg["kind"] == "new")["units"][0]
    assert first()["from"] == 1
    client.patch(f"/topics/{topics[0]['id']}", json={"page_from": 101}, headers=h)
    assert first()["from"] == 101


def test_start_exam_today_progress_and_recall(client):
    h = _headers(client, "road2@example.com")
    s, topics = _subject_with_index(client, h)
    exam = client.post("/exams", json={"title": "Basi di dati", "subject": "Basi di dati", "exam_date": _day(30)}, headers=h).json()
    assert client.put(f"/plan/exams/{exam['id']}", json={}, headers=h).json()["plan_start"] == _day(0)
    started = client.put(f"/plan/exams/{exam['id']}", json={"exam_type": "written", "alt_dates": [_day(60)]}, headers=h).json()
    assert started["exam_type"] == "written" and started["alt_dates"] == [_day(60)]
    plan = client.get("/plan/today?minutes=90", headers=h).json()
    assert plan["day"]["available"] == 90
    status = plan["exams"][0]
    assert status["exam_id"] == exam["id"] and status["units_total"] == 3  # i temi d'esame sono della fase finale
    session = plan["day"]["recommended"][0]
    first = next(seg for seg in session["segments"] if seg["kind"] == "new")["units"][0]
    assert first["id"] == topics[0]["id"] and first["from"] == 1
    # Chiusura: 20 pagine fatte → prima passata finita, il capitolo entra nella memoria.
    done = client.post("/plan/progress", json={"topic_id": topics[0]["id"], "amount": 20}, headers=h).json()
    t = done["topics"][0]
    assert t["progress"] == 1 and t["first_pass_done_at"] == _day(0) and t["mastery"] == 1
    # Il richiamo dello stesso giorno non conta; il suggerimento riparte dal cap. 2.
    again = client.post("/plan/progress", json={"recall": [{"topic_id": topics[0]["id"], "rating": "good"}]}, headers=h).json()
    assert again["topics"][0]["good_streak"] == 0
    nxt = client.get("/plan/today?minutes=90", headers=h).json()["day"]["recommended"][0]
    assert next(seg for seg in nxt["segments"] if seg["kind"] in ("new", "exercises"))["units"][0]["id"] == topics[1]["id"]
    # Errore annotato: il capitolo diventa debole (torna nel richiamo).
    client.post("/mistakes", json={"topic_id": topics[0]["id"], "mistake": "join", "correction": "theta join"}, headers=h)
    weak = next(x for x in client.get("/subjects", headers=h).json()[0]["topics"] if x["id"] == topics[0]["id"])
    assert weak["weak_until"] == _day(14)
    # Togliere l'esame dalla tabella di marcia.
    assert client.delete(f"/plan/exams/{exam['id']}", headers=h).status_code == 204
    assert client.get("/plan/today", headers=h).json()["exams"] == []


def test_prefs_roundtrip_and_validation(client):
    h = _headers(client, "road3@example.com")
    client.patch("/settings", json={"restDays": [6, 7]}, headers=h)
    prefs = client.get("/plan/prefs", headers=h).json()
    assert prefs["week"][5:] == ["off", "off"]  # i vecchi giorni senza studio diventano giorni liberi
    prefs |= {"weekly_hours": 20, "block": 90, "days_off": [_day(3)]}
    assert client.put("/plan/prefs", json=prefs, headers=h).json()["block"] == 90
    assert client.get("/plan/prefs", headers=h).json()["days_off"] == [_day(3)]
    assert client.put("/plan/prefs", json=prefs | {"block": 40}, headers=h).status_code == 422
    assert client.put("/plan/prefs", json=prefs | {"week": ["normal"] * 6}, headers=h).status_code == 422


def test_errors_and_ownership(client):
    h = _headers(client, "road4@example.com")
    other = _headers(client, "road5@example.com")
    s, _ = _subject_with_index(client, h, "Reti")
    exam = client.post("/exams", json={"title": "Reti", "subject": "Reti", "exam_date": _day(1)}, headers=h).json()
    assert client.put(f"/plan/exams/{exam['id']}", json={}, headers=h).json()["detail"] == "too_close"
    empty = client.post("/exams", json={"title": "Vuoto", "subject": "Vuoto", "exam_date": _day(20)}, headers=h).json()
    assert client.put(f"/plan/exams/{empty['id']}", json={}, headers=h).json()["detail"] == "no_subject"
    assert client.put(f"/plan/exams/{exam['id']}", json={}, headers=other).status_code == 404
    assert client.post("/plan/progress", json={"topic_id": s["topics"][0]["id"] if s["topics"] else 999999, "done": True}, headers=other).status_code == 404
    assert client.post("/plan/decide", json={"exam_id": exam["id"], "option": "more_time"}, headers=h).status_code == 404


def test_infeasible_decision_applies_choice(client):
    h = _headers(client, "road6@example.com")
    s = client.post("/subjects", json={"name": "Analisi"}, headers=h).json()
    lines = "\n".join(f"Cap. {i} pp. {1 + 40 * i}-{40 * (i + 1)}" for i in range(12))
    client.post(f"/subjects/{s['id']}/topics/import", json={"text": lines}, headers=h)
    exam = client.post("/exams", json={"title": "Analisi", "subject": "Analisi", "exam_date": _day(10)}, headers=h).json()
    client.put(f"/plan/exams/{exam['id']}", json={"alt_dates": [_day(80)]}, headers=h)
    first = client.get("/plan/today", headers=h).json()
    # Non ci sta già all'avvio: lo si dice subito, con le opzioni.
    assert first["exams"][0]["feasible"] == "red" and first["decision"]["kind"] == "infeasible"
    from main import app  # noqa: F401 — stessa app del client
    from services import plan_service
    from database import engine
    from sqlalchemy.orm import Session
    from models.user_models import User
    with Session(engine) as db:
        user = db.query(User).filter_by(email="road6@example.com").one()
        plan = plan_service.today_plan(user, db, today=date.today() + timedelta(1))
        assert plan["decision"]["kind"] == "infeasible"
        keys = {o["key"] for o in plan["decision"]["options"]}
        assert "move_exam" in keys
        after = plan_service.decide(user, plan_service.Decision(exam_id=exam["id"], option="move_exam"), db, today=date.today() + timedelta(1))
        assert after["exams"][0]["date"] == _day(80) and after["exams"][0]["feasible"] != "red"


def test_backup_keeps_roadmap(client):
    h = _headers(client, "road7@example.com")
    s, topics = _subject_with_index(client, h, "Web")
    exam = client.post("/exams", json={"title": "Web", "subject": "Web", "exam_date": _day(40)}, headers=h).json()
    client.put(f"/plan/exams/{exam['id']}", json={"exam_type": "written_oral", "alt_dates": [_day(70)]}, headers=h)
    client.post("/plan/progress", json={"topic_id": topics[0]["id"], "done": True}, headers=h)
    client.put("/plan/prefs", json=client.get("/plan/prefs", headers=h).json() | {"block": 25}, headers=h)
    exported = client.get("/data/export", headers=h).json()
    other = _headers(client, "road8@example.com")
    assert client.post("/data/import", json=exported, headers=other).status_code in (200, 201)
    t = client.get("/subjects", headers=other).json()[0]["topics"]
    assert [x["title"] for x in t][:2] == [topics[0]["title"], topics[1]["title"]]
    assert t[0]["first_pass_done_at"] == _day(0) and t[3]["kind"] == "past_exam" and t[1]["page_from"] == 21
    e = client.get("/exams", headers=other).json()[0]
    assert e["exam_type"] == "written_oral" and e["alt_dates"] == [_day(70)] and e["plan_start"] == _day(0)
    assert client.get("/plan/prefs", headers=other).json()["block"] == 25


def test_forecast_starts_from_chosen_day(client):
    h = _headers(client, "road9@example.com")
    _subject_with_index(client, h)
    exam = client.post("/exams", json={"title": "Basi di dati", "subject": "Basi di dati", "exam_date": _day(40)}, headers=h).json()
    client.put(f"/plan/exams/{exam['id']}", json={"plan_start": _day(8)}, headers=h)
    days = client.get("/plan/forecast?days=45", headers=h).json()
    assert days and days[0]["date"] >= _day(8) and _day(40) not in [d["date"] for d in days]
    first = days[0]["items"][0]
    assert first["phase"] == "first" and first["units"][0]["title"].startswith("Cap. 1") and first["units"][0]["from"] == 1
    assert client.get("/plan/forecast?days=0", headers=h).status_code == 422
