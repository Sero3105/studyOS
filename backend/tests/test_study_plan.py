"""Tabella di marcia: motore puro (services/study_plan.py), senza database."""
from dataclasses import replace
from datetime import date, timedelta

from schemas.plan_schemas import StudyPrefs
from services import study_plan as sp
from services.study_plan import ExamIn, Log, Unit, plan

MON = date(2026, 12, 7)  # lunedì


def chapters(n, subject=1, pages=20, start_id=1, **kw):
    return tuple(Unit(start_id + i, f"Cap. {i + 1}", position=i, subject_id=subject, size=pages, size_unit="pages",
                      page_from=1 + i * pages, **kw) for i in range(n))


def exam(units, days=42, eid=1, subject=1, **kw):
    return ExamIn(eid, f"Esame {eid}", subject, MON + timedelta(days), units, plan_start=MON, **kw)


def new_units(day):
    return [u for s in day["recommended"] for seg in s["segments"] if seg["kind"] in ("new", "exercises") for u in seg["units"]]


def test_memory_model():
    # Curva dell'oblio FSRS-6: R(S, S) = 0,9; l'intervallo la inverte.
    assert abs(sp.retrievability(10, 10) - 0.9) < 1e-9 and sp.retrievability(0, 3) == 1
    assert abs(sp.interval(10, 0.9) - 10) < 1e-9 and sp.interval(10, 0.8) > 10
    u = replace(Unit(1), **sp.first_pass_fields(Unit(1), MON))
    assert u.mem_s == sp.W[2] and u.mem_d == 5.5 and sp.mastery_of(u) == 1
    # Il richiamo del giorno stesso (blurting) non conta; due giorni dopo "bene" allunga la stabilità.
    assert sp.recall_fields(u, "good", MON) == {}
    good = sp.recall_fields(u, "good", MON + timedelta(2))
    hard = sp.recall_fields(u, "so_so", MON + timedelta(2))
    bad = sp.recall_fields(u, "no", MON + timedelta(2))
    assert good["mem_s"] > hard["mem_s"] > u.mem_s > bad["mem_s"]
    assert good["good_streak"] == 1 and bad["good_streak"] == 0 and bad["weak_until"] == MON + timedelta(16)
    # Tre "bene" in giorni diversi: consolidato. Un errore annotato lo rende più difficile e debole per 14 giorni.
    for k in (2, 9, 30): u = replace(u, **sp.recall_fields(u, "good", MON + timedelta(k)))
    assert sp.mastery_of(u) == 3
    m = sp.mistake_fields(u, MON)
    assert m["mem_d"] > u.mem_d and m["weak_until"] == MON + timedelta(14)
    assert sp.mistake_fields(Unit(2), MON) == {}  # prima della prima passata non cambia nulla


def test_first_day_follows_course_order_one_subject():
    result, _ = plan([exam(chapters(10))], StudyPrefs(), [], {}, MON)
    day = result["day"]
    assert len(day["recommended"]) == 1  # una materia
    units = new_units(day)
    assert units[0]["id"] == 1 and units[0]["from"] == 1  # si parte dal cap. 1, pagina 1
    assert [u["id"] for u in units] == sorted(u["id"] for u in units)
    # Nessun richiamo il primo giorno (nulla da richiamare), richiamo libero finale se la sessione è lunga.
    kinds = [s["kind"] for s in day["recommended"][0]["segments"]]
    assert "recall" not in kinds and (kinds[-1] == "self_test" or day["recommended"][0]["minutes"] < 40)
    status = result["exams"][0]
    assert status["zone"] == "ok" and status["feasible"] == "green" and status["initial_estimate"]
    assert status["week"]["min"] <= status["week"]["target"] and status["week"]["range"]["from"]["id"] == 1


def test_deterministic_and_day_frozen():
    ex, prefs = [exam(chapters(10))], StudyPrefs()
    a, state = plan(ex, prefs, [], {}, MON)
    b, _ = plan(ex, prefs, [], {}, MON)
    assert a == b
    # Stesso giorno, stesso stato: il suggerimento non cambia; con un'ora dichiarata si rifà su 60′.
    again, state = plan(ex, prefs, [], state, MON)
    assert again["day"] == a["day"]
    short, _ = plan(ex, prefs, [], state, MON, minutes=60)
    assert short["day"]["available"] == 60 and sum(s["minutes"] for s in short["day"]["recommended"]) <= 60


def test_recall_opens_session_after_chapters_are_done():
    units = list(chapters(8))
    for i in range(3):
        units[i] = replace(units[i], **sp.first_pass_fields(units[i], MON - timedelta(10 - i)))
    result, _ = plan([exam(tuple(units))], StudyPrefs(), [], {}, MON)
    segs = result["day"]["recommended"][0]["segments"]
    assert segs[0]["kind"] == "recall" and 5 <= segs[0]["minutes"] <= 25
    # Prima i capitoli più a rischio (finiti prima), poi si riprende dal cap. 4.
    assert segs[0]["units"][0]["id"] == 1
    assert new_units(result["day"])[0]["id"] == 4


def test_missed_day_is_redistributed_or_jolly():
    ex = [exam(chapters(12))]
    prefs = StudyPrefs(jolly_per_week=0)
    _, state = plan(ex, prefs, [], {}, MON)
    planned_tue = state["week"]["exams"]["1"]["days"][(MON + timedelta(1)).isoformat()]
    # Lunedì saltato: martedì il target sale (niente lista di arretrati) e c'è un avviso.
    tue, _ = plan(ex, prefs, [], dict(state), MON + timedelta(1))
    rec = sum(s["minutes"] for s in tue["day"]["recommended"])
    assert rec > planned_tue - 5
    assert any(n["code"] == "redistributed" for n in tue["notices"])
    # Con un jolly il lunedì perso non pesa sugli altri giorni.
    with_jolly, _ = plan(ex, StudyPrefs(jolly_per_week=1), [], dict(state), MON + timedelta(1))
    assert any(n["code"] == "jolly" for n in with_jolly["notices"])
    assert not any(n["code"] == "redistributed" for n in with_jolly["notices"])


def test_week_target_frozen_within_deadband():
    ex = [exam(chapters(12))]
    _, state = plan(ex, StudyPrefs(), [], {}, MON)
    frozen = state["week"]["exams"]["1"]["target"]
    # Un po' di studio in più lunedì: il target della settimana non si muove.
    logs = [Log(MON, 30, 1, 1)]
    _, state2 = plan(ex, StudyPrefs(), logs, dict(state), MON + timedelta(1))
    assert state2["week"]["exams"]["1"]["target"] == frozen


def test_pace_learned_from_finished_chapters():
    units = list(chapters(6))
    for i in range(3): units[i] = replace(units[i], **sp.first_pass_fields(units[i], MON - timedelta(3 - i)))
    # 20 pagine a 6 min = 120′ previsti; ne servono 240 (in due sessioni, più il richiamo): lo studente è più lento.
    logs = [Log(MON - timedelta(3 - i), 120, 1, i + 1) for i in range(3) for _ in range(2)]
    f = sp.pace_factors(units, logs, StudyPrefs(), 0.2)
    assert 1.3 < f[1][0] < 2.0 and f[1][1] == 3
    # Senza dati si resta a 1; la scelta dello studente vince.
    assert sp.pace_factors(units, [], StudyPrefs(), 0.2)[1] == (1.0, 0)
    assert sp.pace_factors(units, logs, StudyPrefs(pace_override={1: 3.0}), 0.2)[1][0] == 0.5


def test_realization_moves_slowly():
    prefs = StudyPrefs()
    # Quattro settimane senza studio: la capacità scende, ma al massimo di 0,10 a settimana.
    rho = sp.realization(prefs, [], set(), MON, MON - timedelta(28), None)
    assert rho[0] == 0.7
    # Stessa settimana: non si ricalcola.
    assert sp.realization(prefs, [], set(), MON + timedelta(3), MON - timedelta(28), {"week": MON.isoformat(), "values": [0.9] * 7}) == [0.9] * 7


def test_two_exams_nearest_first_and_focus_days():
    near = exam(chapters(6, subject=1), days=14, eid=1, subject=1)
    far = exam(chapters(6, subject=2, start_id=100), days=40, eid=2, subject=2)
    result, _ = plan([near, far], StudyPrefs(), [], {}, MON)
    week = {e["exam_id"]: e["week"]["target"] for e in result["exams"]}
    assert week[1] > week[2] > 0  # modalità focus: più tempo all'esame vicino, l'altro non si ferma
    # Nei 3 giorni prima dell'esame vicino si studia solo quella materia.
    day, _ = plan([near, far], StudyPrefs(), [], {}, MON + timedelta(11))
    assert {s["exam_id"] for s in day["day"]["recommended"]} <= {1}
    assert any(r["code"] == "focus_days" for r in day["day"]["reasons"])


def test_final_phase_simulates_the_exam():
    done = tuple(replace(u, **sp.first_pass_fields(u, MON - timedelta(20))) for u in chapters(6))
    result, _ = plan([exam(done, days=5)], StudyPrefs(), [], {}, MON)
    session = result["day"]["recommended"][0]
    assert session["phase"] == "final"
    kinds = [s["kind"] for s in session["segments"]]
    assert kinds[0] == "recall" and "oral_sim" in kinds
    # Scritto con temi d'esame: simulazione cronometrata se c'è tempo.
    paper = Unit(50, "Tema 2024", position=10, kind="past_exam", size=1, size_unit="papers")
    written, _ = plan([exam(done + (paper,), days=5, exam_type="written")], StudyPrefs(), [], {}, MON, minutes=200)
    assert "mock_exam" in [s["kind"] for s in written["day"]["recommended"][0]["segments"]]


def test_infeasible_plan_offers_quantified_options():
    # 12 capitoli da 40 pagine in 10 giorni: non ci sta; con l'appello di marzo sì.
    ex = [exam(chapters(12, pages=40), days=10, alt_dates=(MON + timedelta(80),))]
    state = {}
    for k in (0, 1):  # infattibile per due valutazioni: si chiede
        result, state = plan(ex, StudyPrefs(), [], state, MON + timedelta(k) if k else MON)
    assert result["exams"][0]["feasible"] == "red"
    decision = result["decision"]
    assert decision and decision["kind"] == "infeasible"
    keys = {o["key"] for o in decision["options"]}
    assert "move_exam" in keys
    assert sum(o["recommended"] for o in decision["options"]) == 1
    # Ogni opzione rende il piano fattibile (verificata rieseguendo il motore).
    move = next(o for o in decision["options"] if o["key"] == "move_exam")
    assert move["date"] == (MON + timedelta(80)).isoformat()


def test_lighten_keeps_core_and_order():
    units = tuple(replace(u, importance="extra" if u.id in (9, 10) else "core" if u.id <= 3 else "normal") for u in chapters(10, pages=40))
    ex = [exam(units, days=12)]
    opts = sp.options(ex, StudyPrefs(), [0.8] * 7, {1: 1.0}, MON, 1)
    lighten = next((o for o in opts if o["key"] == "lighten"), None)
    if lighten:
        ids = {u["id"]: u["mode"] for u in lighten["units"]}
        assert not ids.keys() & {1, 2, 3}  # i capitoli core non si toccano
        assert ids.get(10) in (None, "skip")


def test_unsized_and_cut_at_natural_boundaries():
    # Un capitolo di 20 pagine (120′) in 90′: si taglia a pagine intere, mai un resto sotto i 20′.
    result, _ = plan([exam(chapters(3))], StudyPrefs(), [], {}, MON, minutes=90)
    first = new_units(result["day"])[0]
    assert first["unit"] == "pages" and first["to"] - first["from"] + 1 == first["amount"] and not first["finishes"]
    left = (20 - first["amount"]) * 6
    assert left >= sp.MIN_CHUNK
    # Argomenti con solo il titolo: 60′ di default.
    only_titles = tuple(Unit(i, f"T{i}", position=i) for i in range(1, 4))
    r2, _ = plan([exam(only_titles)], StudyPrefs(), [], {}, MON, minutes=200)
    assert new_units(r2["day"])[0]["id"] == 1


def test_rest_day_and_week_levels():
    sunday = MON + timedelta(6)
    result, _ = plan([exam(chapters(5))], StudyPrefs(), [], {}, sunday)
    assert result["day"].get("rest") and not result["day"]["recommended"]
    light = StudyPrefs(week=["light"] + ["normal"] * 5 + ["off"])
    assert sp.declared(light, 0) == sp.declared(light, 1) / 2


def test_stuck_unit_asks_once_and_not_now_waits_a_week():
    ex, prefs, state = [exam(chapters(10))], StudyPrefs(), {}
    for k in range(4):  # suggerito e mai avanzato: al terzo giorno chiede
        result, state = plan(ex, prefs, [], state, MON + timedelta(k))
    assert result["decision"]["kind"] == "stuck" and result["decision"]["unit"]["id"] == 1
    assert {o["key"] for o in result["decision"]["options"]} == {"later", "light", "extra", "keep"}
    state["dismissed"] = {"1": {"week": MON.isoformat(), "deficit": 0}}
    result, _ = plan(ex, prefs, [], state, MON + timedelta(3))
    assert result["decision"] is None
    # Size non intera quasi finita: mai un intervallo vuoto ("pp. 55–54").
    u = Unit(1, "x", size=10.4, size_unit="pages", page_from=1, progress=0.97)
    label = sp._amount_label(u, 30, {})
    assert label["amount"] >= 1 and label["to"] >= label["from"] and label["finishes"]


def test_past_exam_in_pages_is_one_paper():
    pages = Unit(1, "Tema", kind="past_exam", size=5, size_unit="pages")
    papers = Unit(2, "Temi", kind="past_exam", size=5, size_unit="papers")
    assert sp._paper_minutes(pages, {}) == sp.unit_minutes(pages, {})
    assert sp._paper_minutes(papers, {}) == sp.unit_minutes(papers, {}) / 5


def test_days_before_start_are_not_missed_and_done_today_is_said():
    wed = MON + timedelta(2)
    ex = [replace(exam(chapters(10)), plan_start=wed)]
    logs = [Log(wed, 150, 1, 1, "study", 3)]
    result, _ = plan(ex, StudyPrefs(), logs, {}, wed)
    assert not any(n["code"] == "jolly" for n in result["notices"])  # lunedì e martedì erano prima dell'avvio
    assert result["day"]["recommended"] == [] and result["day"]["reasons"][-1]["code"] == "done_today"


def test_plan_start_holds_back_time_and_forecast_walks_course_order():
    later = MON + timedelta(10)
    ex = [exam(chapters(4), days=40), replace(exam(chapters(4, subject=2, start_id=10), days=30, eid=2, subject=2), plan_start=later)]
    ev = sp.evaluate(ex, StudyPrefs(), [sp.RHO0] * 7, {}, MON)
    share = sp._alloc(ev, 2).share[2]
    assert all(m == 0 for d, m in share.items() if d < later)  # "da quando" vale anche per le quote
    days = sp.forecast(ev, {}, MON, 60)
    first = [i for d in days for i in d["items"] if i["exam_id"] == 2]
    assert days[0]["date"] == MON.isoformat() and min(d["date"] for d in days if any(i["exam_id"] == 2 for i in d["items"])) >= later.isoformat()
    pages = [(u["id"], u["from"], u["to"]) for i in first if i["phase"] == "first" for u in i["units"]]
    assert pages[0][:2] == (10, 1) and all(a <= b for _, a, b in pages)  # cap. 1 dalla pagina 1, in ordine
    assert [p[0] for p in pages] == sorted(p[0] for p in pages)
    result, _ = plan(ex, StudyPrefs(), [], {}, MON)
    status = next(e for e in result["exams"] if e["exam_id"] == 2)
    assert status["t50"] >= later.isoformat()  # la proiezione non conta i giorni prima dell'inizio
    assert ex[1].date.isoformat() not in [d["date"] for d in days if any(i["exam_id"] == 2 for i in d["items"])]  # giorno d'esame libero


def test_time_studied_today_is_not_counted_twice():
    # Oggi già studiato (su materiale già segnato come fatto): il materiale che resta va nei giorni dopo, tutto.
    ex = [exam(chapters(4), days=12)]
    ev = sp.evaluate(ex, StudyPrefs(), [sp.RHO0] * 7, {}, MON, used=600)
    days = sp.forecast(ev, {}, MON, 30)
    assert days[0]["date"] != MON.isoformat()  # oggi non resta niente
    pages = [u for d in days for i in d["items"] if i["phase"] == "first" for u in i["units"]]
    assert pages[-1]["id"] == 4 and pages[-1]["to"] == 80 and pages[-1]["finishes"]  # fino all'ultima pagina
    result, _ = plan(ex, StudyPrefs(), [Log(MON, 600, 1, 1, "study", 3)], {}, MON)
    assert not result["day"]["recommended"]
