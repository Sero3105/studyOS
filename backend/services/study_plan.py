"""Tabella di marcia: motore deterministico (niente AI), funzioni pure. Vedi reports/Piano di studio adattivo.md.

Metodo (evidenze nel report):
- Prima passata in ordine di corso (cap. 1 → N), una materia per sessione: mescolare capitoli o materie non aiuta su testi
  espositivi (Brunmair & Richter 2019), lo studio a blocchi sì con categorie diverse (Carvalho & Goldstone 2014).
- Ogni sessione si apre con il richiamo dei capitoli già fatti (pratica di recupero, g ≈ 0,5) e si chiude con 5′ di
  richiamo libero. Conta distanziare, non la data esatta (Latimier 2021): FSRS serve solo a scegliere *cosa* richiamare.
  Un capitolo è consolidato dopo 3 "ricordavo bene" in giorni diversi (successive relearning, Rawson & Dunlosky).
- Fase finale: simulazioni d'orale, temi d'esame, esercizi misti.

Pianificazione (controllo a orizzonte mobile): non si salvano task futuri. A ogni richiesta si ricalcola tutto dallo stato
(coda ordinata delle unità, progressi, sessioni, preferenze). Contro il nervosismo (Blackburn 1986): il target della
settimana si congela il lunedì (banda morta 15%), il suggerimento di oggi resta fisso finché non cambia qualcosa.
Margine unico per esame prima della fase finale (Critical Chain); più esami: EDF "fluido", ottimo su una risorsa sola,
quindi il test di fattibilità è esatto. Un giorno perso non crea arretrato: si ridistribuisce, o lo assorbe un jolly.
Il ritmo (minuti per pagina) e la capacità reale (ore fatte / dichiarate) si imparano dallo storico, con limiti di variazione.

Etichette nei commenti: [E] evidenza, [P] pratica di prodotti esistenti, [D] default di design da tarare.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from math import ceil, exp, log, sqrt

# --- Lavoro ---
M_PER = {'pages': 6.0, 'slides': 1.5, 'exercises': 12.0, 'papers': 150.0, 'minutes': 1.0}  # minuti per unità [D; pagina: Rice CTE]
UNSIZED = 60  # argomento con solo il titolo [D]
DIFF = {1: 0.72, 2: 1.0, 3: 1.38}  # Rice: 250/180/130 parole al minuto [E/D]
LIGHT = 0.4  # lettura veloce [D]
M_RECALL = 5.0  # minuti per capitolo richiamato [D]
RECALL = {'light': 0.10, 'standard': 0.20, 'intense': 0.30}  # quota di sessione per il richiamo [D]
FINAL_RECALL = 0.35
MIN_CHUNK = 20  # niente "pp. 71–72 domani" [D]

# --- Tempo ---
LEVEL = {'off': 0.0, 'light': 0.5, 'normal': 1.0, 'full': 1.4}  # [D; P: Easy Days di Anki]
RHO0 = 0.8  # all'inizio si pianifica l'80% delle ore dichiarate (planning fallacy) [E/D]
PHI = {'oral': 0.20, 'written': 0.35, 'written_oral': 0.30}  # quota di giorni per la fase finale [D]
FINAL_MULT = {'auto': 1.0, 'short': 0.5, 'long': 1.5}
FINAL_BOX = 0.75  # la fase finale usa al massimo il 75% della giornata: resta spazio per gli altri esami [D]
FOCUS_SHARE = 0.75  # modalità focus: quota dell'esame più vicino [D]
DEADBAND = 0.15  # target settimanale: cambia a metà settimana solo oltre il 15% [E: Blackburn; D]

# --- Memoria (FSRS-6, pesi di default di py-fsrs) ---
W = (0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
     1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542)
FACTOR = 0.9 ** (-1 / W[20]) - 1  # così R(S, S) = 0,9
START_D = {1: 4.0, 2: 5.5, 3: 7.0}  # un capitolo non è una flashcard: difficoltà iniziale dalla difficoltà [D]
CONSOLIDATED = 3
WEAK_DAYS = 14


def _clamp(x, lo, hi): return max(lo, min(hi, x))
def _days(a: date, b: date): return [a + timedelta(i) for i in range((b - a).days)]  # [a, b)
def _monday(d: date) -> date: return d - timedelta(d.weekday())
def _r5(x: float) -> int: return int(5 * round(x / 5))


@dataclass(frozen=True)
class Unit:
    """Un argomento come unità di studio. Il motore legge gli stessi attributi dalle righe `Topic`."""
    id: int
    title: str = ''
    position: int = 0
    subject_id: int = 1
    kind: str = 'theory'  # theory, exercises, past_exam, lab, other
    size: float | None = None
    size_unit: str | None = None
    page_from: int | None = None
    difficulty: int = 2
    importance: str = 'normal'
    mode: str = 'full'
    progress: float = 0.0
    first_pass_done_at: date | None = None
    mem_s: float | None = None
    mem_d: float | None = None
    last_recall_at: date | None = None
    good_streak: int = 0
    weak_until: date | None = None


@dataclass(frozen=True)
class ExamIn:
    id: int
    title: str
    subject_id: int
    date: date
    units: tuple = ()  # in ordine di corso
    exam_type: str = 'oral'
    priority: int = 2
    plan_start: date | None = None
    final_days: int | None = None
    plan_buffer: float | None = None
    days_off: frozenset = frozenset()
    alt_dates: tuple = ()


@dataclass(frozen=True)
class Log:
    day: date
    minutes: int
    subject_id: int | None = None
    topic_id: int | None = None
    kind: str = 'study'
    focus: int | None = None


# ---------------------------------------------------------------- memoria del capitolo

def retrievability(days: float, s: float) -> float:
    return (1 + FACTOR * max(0.0, days) / s) ** -W[20]


def interval(s: float, r: float) -> float:
    """Giorni dopo cui il ricordo scende a `r`."""
    return s / FACTOR * (r ** (-1 / W[20]) - 1)


def _mem(u, today: date) -> tuple[float, float, date]:
    """Stabilità, difficoltà e ultimo passaggio, con i default di un capitolo appena finito."""
    last = u.last_recall_at or u.first_pass_done_at or today
    return u.mem_s or W[2], u.mem_d or START_D.get(u.difficulty, 5.5), last


def first_pass_fields(u, today: date) -> dict:
    """Prima passata finita: memoria iniziale come un "Good" (S = 2,31 giorni)."""
    return {'progress': 1.0, 'first_pass_done_at': today, 'mem_s': W[2], 'mem_d': START_D.get(u.difficulty, 5.5),
            'last_recall_at': today, 'good_streak': 0}


def recall_fields(u, rating: str, today: date) -> dict:
    """Autovalutazione dopo il richiamo: bene = Good, così così = Hard, no = Again (FSRS-6). Niente "Facile":
    è il voto più esposto alla sovrastima. Un secondo richiamo nello stesso giorno non conta [E: FSRS, same-day]."""
    s, d, last = _mem(u, today)
    if u.first_pass_done_at is None: return {}
    if last >= today and u.last_recall_at == today:
        return {'weak_until': today + timedelta(WEAK_DAYS)} if rating == 'no' else {}
    grade = {'no': 1, 'so_so': 2, 'good': 3}[rating]
    r = retrievability((today - last).days, s)
    d0_easy = W[4] - exp(W[5] * 3) + 1
    d = _clamp(W[7] * d0_easy + (1 - W[7]) * (d - W[6] * (grade - 3) * (10 - d) / 9), 1, 10)
    if grade == 1:
        s = min(s, W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * exp(W[14] * (1 - r)))
    else:
        s = s * (1 + exp(W[8]) * (11 - d) * s ** -W[9] * (exp(W[10] * (1 - r)) - 1) * (W[15] if grade == 2 else 1))
    out = {'mem_s': s, 'mem_d': d, 'last_recall_at': today}
    if grade == 3: out['good_streak'] = u.good_streak + 1
    if grade == 1: out |= {'good_streak': 0, 'weak_until': today + timedelta(WEAK_DAYS)}
    return out


def mistake_fields(u, today: date) -> dict:
    """Errore annotato dopo la prima passata: mezzo lapse (difficoltà come un "Hard") e priorità nel richiamo per 14 giorni."""
    if u.first_pass_done_at is None: return {}
    _, d, _ = _mem(u, today)
    return {'mem_d': min(10.0, d + W[6] * (10 - d) / 9), 'weak_until': today + timedelta(WEAK_DAYS)}


def mastery_of(u) -> int:
    """0 da fare, 1 studiato, 2 ripassato (1-2 richiami riusciti), 3 consolidato."""
    if u.first_pass_done_at is None: return 0
    return 3 if u.good_streak >= CONSOLIDATED else 2 if u.good_streak >= 1 else 1


def mastery_fields(u, mastery: int, today: date) -> dict:
    """Lo studente imposta a mano lo stato: la memoria si allinea (studiato S 2,31; ripassato 10; sicuro 30 giorni)."""
    if mastery == 0:
        return {'progress': 0.0, 'first_pass_done_at': None, 'mem_s': None, 'mem_d': None, 'last_recall_at': None, 'good_streak': 0}
    out = {} if u.first_pass_done_at else first_pass_fields(u, today)
    return out | {'mem_s': {1: W[2], 2: 10.0, 3: 30.0}[mastery], 'good_streak': {1: 0, 2: 1, 3: CONSOLIDATED}[mastery], 'last_recall_at': today}


# ---------------------------------------------------------------- lavoro e ritmo

def base_minutes(u) -> float:
    if u.size is None: return UNSIZED
    return u.size * M_PER.get(u.size_unit or 'pages', M_PER['pages'])


def unit_minutes(u, f: dict) -> float:
    """Minuti della prima passata intera, al ritmo dello studente."""
    return base_minutes(u) * DIFF.get(u.difficulty, 1.0) * f.get(u.subject_id, 1.0) * (LIGHT if u.mode == 'light' else 1)


def est_left(u, f: dict) -> float:
    if u.mode == 'skip' or u.first_pass_done_at or u.kind == 'past_exam': return 0.0
    return unit_minutes(u, f) * (1 - _clamp(u.progress, 0, 1))


def pace_factors(units: list, logs: list[Log], prefs, recall_share: float) -> dict[int, tuple[float, int]]:
    """Fattore di velocità per materia (minuti reali / minuti modello), bayesiano gerarchico sul logaritmo:
    ogni capitolo finito è un'osservazione; la materia si appoggia alla media globale, che si appoggia a 1.
    Pesi: 0,85 per capitolo più vecchio, metà per le sessioni distratte. Sessioni < 5′ escluse, > 180′ troncate [D]."""
    minutes, focus = defaultdict(float), defaultdict(list)
    for s in logs:
        if s.topic_id is None or s.kind not in ('study', 'exercises', 'lab') or s.minutes < 5: continue
        minutes[s.topic_id] += min(180, s.minutes)
        if s.focus: focus[s.topic_id].append(s.focus)
    firsts = {}
    for u in sorted(units, key=lambda u: u.position): firsts.setdefault(u.subject_id, u.id)
    done = sorted((u for u in units if u.first_pass_done_at and minutes.get(u.id) and u.kind != 'past_exam'),
                  key=lambda u: u.first_pass_done_at, reverse=True)
    obs = []
    for rank, u in enumerate(done):
        model = base_minutes(u) * DIFF.get(u.difficulty, 1.0) * (LIGHT if u.mode == 'light' else 1)
        # shortcut: il timer registra il blocco intero sull'argomento nuovo; si toglie la quota di richiamo (che manca solo al primo
        # capitolo). Basta finché la sessione è un blocco solo; con segmenti registrati a parte si userebbero i minuti veri.
        actual = minutes[u.id] * (1 if u.id == firsts.get(u.subject_id) else 1 - recall_share)
        x = _clamp(log(actual / model), -log(3), log(3))
        w = 0.85 ** rank * (0.5 if focus[u.id] and sum(focus[u.id]) / len(focus[u.id]) < 1.5 else 1)
        obs.append((u.subject_id, x, w))
    g = sum(w * x for _, x, w in obs) / (2 + sum(w for *_, w in obs))
    out = {}
    for subject in {u.subject_id for u in units}:
        mine = [(x, w) for s, x, w in obs if s == subject]
        f = _clamp(exp((3 * g + sum(w * x for x, w in mine)) / (3 + sum(w for _, w in mine))), 0.4, 3.0)
        override = prefs.pace_override.get(subject)
        out[subject] = (override / M_PER['pages'] if override else f, len(mine))
    return out


# ---------------------------------------------------------------- capacità

def declared(prefs, weekday: int) -> float:
    """Minuti dichiarati per quel giorno della settimana (0 = lunedì)."""
    if prefs.minutes_override[weekday] is not None: return float(prefs.minutes_override[weekday])
    total = sum(LEVEL[x] for x in prefs.week)
    return prefs.weekly_hours * 60 * LEVEL[prefs.week[weekday]] / total if total else 0.0


def realization(prefs, logs: list[Log], blocked: set[date], today: date, since: date, prev: dict | None) -> list[float]:
    """Quota delle ore dichiarate davvero studiate, per giorno della settimana: ultime 4 settimane, le recenti pesano di più
    [P: Yesterday's Weather]. Si aggiorna solo il lunedì e al massimo di ±0,10 a settimana [D]. Il piano non supera mai il dichiarato."""
    monday = _monday(today)
    if prev and prev.get('week') == monday.isoformat(): return prev['values']
    old = prev['values'] if prev else [RHO0] * 7
    per_day = defaultdict(float)
    for s in logs: per_day[s.day] += s.minutes
    p0 = sum(declared(prefs, i) for i in range(7))
    num_all, den_all = RHO0 * p0, p0
    num, den = [0.0] * 7, [0.0] * 7
    for k in range(1, 5):
        start, w = monday - timedelta(7 * k), 0.7 ** (k - 1)
        if start < _monday(since): break
        for i in range(7):
            d = start + timedelta(i)
            dec = 0 if d in blocked or d < since else declared(prefs, i)
            if dec <= 0: continue
            num_all += w * per_day[d]; den_all += w * dec; num[i] += w * per_day[d]; den[i] += w * dec
    rho_all = num_all / den_all if den_all else RHO0
    out = []
    for i in range(7):
        k = 2 * declared(prefs, i)
        new = _clamp((rho_all * k + num[i]) / (k + den[i]), 0.3, 1.0) if k else rho_all
        out.append(round(old[i] + _clamp(new - old[i], -0.10, 0.10), 3))
    return out


def capacity_fn(prefs, rho: list[float], exam_days: set[date]):
    """Minuti pianificabili in un giorno: 0 nei giorni liberi, d'esame e (se scelto) alla vigilia."""
    off = set(prefs.days_off) | exam_days
    if prefs.rest_before_exam: off |= {d - timedelta(1) for d in exam_days}
    def cap(d: date) -> float:
        if d in off or prefs.week[d.weekday()] == 'off' and prefs.minutes_override[d.weekday()] is None: return 0.0
        return min(rho[d.weekday()] * declared(prefs, d.weekday()), prefs.daily_max_minutes)
    return cap


# ---------------------------------------------------------------- fasi e allocazione

@dataclass
class Timeline:
    exam: ExamIn
    days: list  # giorni di studio dell'esame, da plan_start
    T1: date  # inizio della fase finale
    T1p: date  # fine prevista della prima passata (poi il margine)
    buffer: float  # margine in minuti
    r: float  # quota di sessione per il richiamo
    W1: float  # minuti della prima passata ancora da fare, richiamo compreso
    WF: float  # minuti della fase finale da qui all'esame
    phase: str
    f: float


def buffer_minutes(prefs, first_days: list[date], cap) -> float:
    """β% della capacità della prima passata, tra 2 e 7 giorni di studio, mai più di metà [D; P: CCPM]."""
    total = sum(cap(d) for d in first_days)
    if not first_days: return 0.0
    avg = total / len(first_days)
    return min(total / 2, _clamp(prefs.buffer_pct / 100 * total, 2 * avg, 7 * avg))


def timeline(e: ExamIn, cap, prefs, f: dict, today: date) -> Timeline:
    start = e.plan_start or today
    days = [d for d in _days(start, e.date) if cap(d) > 0 and d not in e.days_off]
    n = len(days)
    F = e.final_days or round(_clamp(PHI.get(e.exam_type, 0.2) * n * FINAL_MULT[prefs.final_phase], 2, 14))
    F = min(F, max(1, n // 2)) if n else 0  # almeno metà dei giorni alla prima passata
    T1 = days[-F] if F else e.date
    first = [d for d in days if d < T1]
    B = e.plan_buffer if e.plan_buffer is not None else buffer_minutes(prefs, first, cap)
    T1p, acc = T1, 0.0
    for d in reversed(first):
        if acc >= B: break
        acc += cap(d); T1p = d
    r = RECALL[prefs.recall_share] * (1.2 if prefs.weekly_cumulative else 1)
    W1 = sum(est_left(u, f) for u in e.units) / (1 - r)
    WF = FINAL_BOX * sum(cap(d) for d in days if d >= max(T1, today))
    return Timeline(e, days, T1, T1p, B, r, W1, WF, 'final' if today >= T1 or W1 <= 0 else 'first', f.get(e.subject_id, 1.0))


def focus_owner(tls: list[Timeline], cap, prefs, today: date) -> dict[date, int]:
    """I `focus_days` giorni di studio prima di ogni esame sono solo per quella materia; se due si sovrappongono vince il primo."""
    owner = {}
    for t in sorted(tls, key=lambda t: (t.exam.date, t.exam.id)):
        d, left = t.exam.date, prefs.focus_days
        while left > 0 and d > today:
            d -= timedelta(1)
            if cap(d) <= 0 or d in t.exam.days_off: continue
            owner.setdefault(d, t.exam.id); left -= 1
    return owner


@dataclass
class Allocation:
    share: dict  # esame → giorno → minuti
    residual: dict  # giorno → minuti non assegnati (margine in più)
    short: dict  # esame → minuti di prima passata che non ci stanno


def allocate(tls: list[Timeline], cap, owner: dict, today: date, loose: bool, focus_q: float | None = None) -> Allocation:
    """EDF fluido [E]: in ordine di scadenza, ogni lavoro prende la stessa frazione di ciò che resta in ogni giorno della sua
    finestra, quanto basta a finirlo. `loose`: la prima passata può usare anche il margine (scadenza T1 invece di T1').
    `focus_q`: l'esame più vicino con prima passata aperta prende almeno questa quota di ogni giorno, finché non ha finito."""
    last = max((t.exam.date for t in tls), default=today)
    residual = {d: cap(d) for d in _days(today, last) if cap(d) > 0}
    share = {t.exam.id: defaultdict(float) for t in tls}
    short = {}
    jobs = []
    for t in tls:
        # Prima di "da quando" l'esame non prende tempo: la scelta dello studente vale anche per le quote.
        start = max(today, t.exam.plan_start or today)
        if t.W1 > 0: jobs.append((t.T1 if loose else t.T1p, 0, t, start, t.W1))
        if t.WF > 0: jobs.append((t.exam.date, 1, t, max(start, t.T1) if t.W1 > 0 else start, t.WF))
    jobs.sort(key=lambda j: (j[0], -j[2].exam.priority, j[2].exam.id, j[1]))
    focus = next((j for j in sorted(jobs, key=lambda j: (j[2].exam.date, j[2].exam.id)) if j[1] == 0), None) if focus_q else None
    if focus: jobs.remove(focus); jobs.insert(0, focus)
    for deadline, final, t, release, work in jobs:
        eid = t.exam.id
        win = [d for d in sorted(residual) if release <= d < deadline and d not in t.exam.days_off and owner.get(d, eid) == eid]
        C = sum(residual[d] for d in win)
        if not final and work > C + 1e-6: short[eid] = work - C
        if C <= 0: continue
        rate = min(1.0, work / C)
        if focus and (t, final) == (focus[2], 0): rate = min(1.0, max(focus_q, rate))
        need = work
        for d in win:
            give = min(rate * residual[d], need) if focus and (t, final) == (focus[2], 0) else rate * residual[d]
            share[eid][d] += give; residual[d] -= give; need -= give
            if need <= 1e-9: break
    return Allocation(share, residual, short)


def shares(tls, cap, owner, prefs, today, loose: bool) -> Allocation:
    """Parallelo, oppure focus sull'esame più vicino (75%), abbassato per bisezione se fa saltare un altro esame [D]."""
    par = allocate(tls, cap, owner, today, loose)
    if prefs.multi_exam_mode != 'focus' or sum(1 for t in tls if t.W1 > 0) < 2: return par
    ok = lambda a: set(a.short) <= set(par.short)
    best = allocate(tls, cap, owner, today, loose, FOCUS_SHARE)
    if ok(best): return best
    lo, hi, best = 0.0, FOCUS_SHARE, par
    for _ in range(6):
        mid = (lo + hi) / 2
        a = allocate(tls, cap, owner, today, loose, mid)
        if ok(a): best, lo = a, mid
        else: hi = mid
    return best


@dataclass
class Evaluation:
    tls: list
    cap: object
    owner: dict
    tight: Allocation  # prima passata entro T1' (margine intatto)
    loose: Allocation  # prima passata entro T1 (margine usato)
    feasible: dict  # esame → 'green' | 'yellow' | 'red'
    used: float = 0.0  # minuti già studiati oggi (tutte le materie)


def evaluate(exams: list[ExamIn], prefs, rho: list[float], f: dict, today: date, used: float = 0.0) -> Evaluation:
    """`used`: minuti già studiati oggi. Il lavoro che resta (dai progressi salvati) va nel tempo che resta: le quote di oggi
    sono al netto di quanto fatto, altrimenti quei minuti contano due volte e il materiale in coda non trova posto."""
    cap = capacity_fn(prefs, rho, {e.date for e in exams})
    free = (lambda d: max(0.0, cap(d) - used) if d == today else cap(d)) if used else cap
    tls = [timeline(e, cap, prefs, f, today) for e in exams]
    owner = focus_owner(tls, cap, prefs, today)
    tight, loose = shares(tls, free, owner, prefs, today, False), shares(tls, free, owner, prefs, today, True)
    feasible = {t.exam.id: 'red' if t.exam.id in loose.short else 'yellow' if t.exam.id in tight.short else 'green' for t in tls}
    return Evaluation(tls, cap, owner, tight, loose, feasible, used)


# ---------------------------------------------------------------- previsione per il calendario

def _span(u, used: float, take: float, left: float) -> dict:
    """Pezzo di unità studiato in un giorno: da `used` a `used + take` minuti dei `left` che restano → pagine o quantità."""
    out = {'id': u.id, 'title': u.title, 'minutes': round(take), 'finishes': used + take >= left - 0.5}
    if u.size and u.size_unit and u.size_unit != 'minutes':
        rem, base = u.size * (1 - u.progress), u.size * u.progress
        a, b = base + rem * used / left, base + rem * (used + take) / left
        out |= {'unit': u.size_unit, 'amount': max(1, round(b) - round(a))}
        if u.page_from is not None and u.size_unit == 'pages':
            first = u.page_from + int(a)
            out |= {'from': first, 'to': max(first, u.page_from + ceil(b) - 1)}
    return out


def forecast(ev: Evaluation, f: dict, today: date, horizon: int = 60) -> list[dict]:
    """Cosa c'è da fare ogni giorno, dalle stesse quote del piano: capitoli in ordine (prima passata) o fase finale.
    È una previsione, non un impegno: si ricalcola a ogni apertura, come il resto della tabella di marcia."""
    days: dict = defaultdict(list)
    end = today + timedelta(horizon)
    for t in ev.tls:
        share = _alloc(ev, t.exam.id).share[t.exam.id]
        queue = [[u, est_left(u, f), 0.0] for u in sorted(t.exam.units, key=lambda u: u.position) if est_left(u, f) > 0]
        for d in sorted(share):
            m = share[d]  # oggi: già al netto di quanto studiato (vedi evaluate)
            if m < 10 or d > end: continue
            item = {'exam_id': t.exam.id, 'subject_id': t.exam.subject_id, 'exam': t.exam.title,
                    'phase': 'final' if d >= t.T1 or not queue else 'first', 'minutes': _r5(m), 'units': []}
            new = m * (1 - t.r) if item['phase'] == 'first' else 0.0
            while new > 0.5 and queue:
                u, left, used = queue[0]
                take = min(new, left - used)
                item['units'].append(_span(u, used, take, left))
                queue[0][2] += take; new -= take
                if queue[0][2] >= left - 0.5: queue.pop(0)
            days[d].append(item)
    return [{'date': d.isoformat(), 'items': v} for d, v in sorted(days.items())]


# ---------------------------------------------------------------- composizione della giornata

def _amount_label(u, minutes: float, f: dict) -> dict:
    """Quanto materiale stanno `minutes` minuti: pagine/slide/esercizi interi, mai un resto sotto i 20′ (sforo ≤ 15%)."""
    left = est_left(u, f)
    out = {'id': u.id, 'title': u.title, 'kind': u.kind, 'minutes': round(minutes)}
    if u.size and u.size_unit and u.size_unit != 'minutes' and left > 0:
        per = left / (u.size * (1 - u.progress))  # minuti per pagina
        done = round(u.size * u.progress)
        amount = max(1, int(minutes / per)) if minutes < left else round(u.size) - done
        amount = max(1, min(amount, round(u.size) - done))  # size non intera: l'ultimo resto vale 1, mai un intervallo vuoto
        out |= {'unit': u.size_unit, 'amount': amount, 'done_before': done, 'size': round(u.size), 'finishes': done + amount >= round(u.size)}
        if u.page_from is not None and u.size_unit == 'pages': out |= {'from': u.page_from + done, 'to': u.page_from + done + amount - 1}
    else:
        out['finishes'] = minutes >= left - 1
    return out


def _new_material(e: ExamIn, M: float, f: dict, chunk: float = MIN_CHUNK) -> list[dict]:
    """Con l'ordine fissato il riempimento migliore è il prefisso della coda: le prossime unità, tagliate a confini naturali."""
    segs = []
    for u in sorted(e.units, key=lambda u: u.position):
        left = est_left(u, f)
        if left <= 0: continue
        if M < min(chunk, left): break
        t = left if left <= M or (left - M < MIN_CHUNK and left <= 1.15 * M) else M
        segs.append({'kind': 'exercises' if u.kind == 'exercises' else 'new', 'minutes': round(t), 'units': [_amount_label(u, t, f)]})
        M -= t
        if t < left: break  # l'unità continua domani
    return segs


def _recall_candidates(e: ExamIn, today: date, final: bool) -> list[tuple[float, object]]:
    """Capitoli da richiamare, i più a rischio prima (R crescente, come Anki) [P]. Nella fase finale: tutti quelli che
    all'esame ricorderebbero meno dell'85%. Altrimenti: i non consolidati entrati nella finestra, più i deboli (errori, richiamo fallito)."""
    out = []
    cap_i = max(2.0, 0.25 * (e.date - today).days)  # intervallo massimo rispetto all'esame [E/D: Cepeda]
    for u in e.units:
        if not u.first_pass_done_at or u.mode == 'skip': continue
        s, _, last = _mem(u, today)
        weak = u.weak_until is not None and u.weak_until >= today
        if final:
            r_exam = retrievability((e.date - last).days, s)
            if r_exam < 0.85 or weak: out.append((0.9 - r_exam + 0.1 * weak, u))
            continue
        r = retrievability((today - last).days, s)
        due = (today - last).days >= min(interval(s, 0.93), cap_i)
        if weak or u.good_streak < CONSOLIDATED and due:
            late = (today - last).days > min(interval(s, 0.80), cap_i)
            out.append((0.9 - r + 0.1 * weak + 0.05 * late, u))
    return sorted(out, key=lambda x: (-x[0], x[1].position))


def _recall_cost(u, f: dict) -> float:
    if u.weak_until is not None and u.good_streak == 0 and u.last_recall_at is not None:  # riapprendere solo le parti poco chiare
        return _clamp(0.25 * unit_minutes(u, f), 10, 30)
    return M_RECALL * DIFF.get(u.difficulty, 1.0)


def _pick_recall(cands, budget: float, f: dict, today: date) -> list[dict]:
    picked, used = [], 0.0
    for _, u in cands:
        cost = _recall_cost(u, f)
        if used + cost > budget and picked: break
        if used + cost > budget * 1.15: continue
        picked.append({'id': u.id, 'title': u.title, 'minutes': round(cost), 'weak': u.weak_until is not None and u.weak_until >= today})
        used += cost
    return picked


def build_session(t: Timeline, M: float, prefs, f: dict, today: date, energy: str | None = None, recall_only: bool = False) -> dict:
    """Una sessione di una materia: richiamo (10-25′, fase finale fino a 45′) → materiale nuovo in ordine → 5′ di richiamo libero.
    Fase finale: richiamo dei capitoli più fragili all'esame, poi simulazione d'orale o tema d'esame."""
    e, final = t.exam, t.phase == 'final'
    segs = []
    r = FINAL_RECALL if final else RECALL[prefs.recall_share] + (0.10 if energy == 'low' else 0)
    cands = _recall_candidates(e, today, final)
    short = M < 40 and not final and not recall_only  # sessione corta: 10′ di richiamo, il resto al nuovo [D]
    if cands:
        budget = M if recall_only else 10 if short else _clamp(round(r * M), 10, 45 if final else 25)
        if not final and prefs.weekly_cumulative and today.isoweekday() == prefs.cumulative_day: budget = min(2 * budget, 45, M)
        picked = _pick_recall(cands, min(budget, M), f, today)
        if picked:
            spent = sum(x['minutes'] for x in picked)
            segs.append({'kind': 'recall', 'minutes': spent, 'units': picked}); M -= spent
    if recall_only: return _session(t, segs)
    if final:
        done = [u for _, u in _recall_candidates(e, today, True)] or [u for u in e.units if u.first_pass_done_at]
        papers = _papers(e)
        paper_min = _paper_minutes(papers[0], f) if papers else 0
        if e.exam_type != 'oral' and papers and M >= paper_min:
            segs.append({'kind': 'mock_exam', 'minutes': round(M), 'units': [{'id': papers[0].id, 'title': papers[0].title, 'minutes': round(M)}]})
        elif M >= 10:
            kind = 'oral_sim' if e.exam_type != 'written' else 'mixed'
            pool = [u for u in done if kind == 'oral_sim' or u.kind == 'exercises'] or done
            segs.append({'kind': kind, 'minutes': round(M), 'units': [{'id': u.id, 'title': u.title} for u in pool[:4]]})
        return _session(t, segs)
    close = 5 if M >= 40 else 0
    new = _new_material(e, M - close, f, 15 if short else MIN_CHUNK)
    if not new and segs and M >= 10:  # niente di nuovo: il tempo resta al richiamo
        more = _pick_recall([c for c in cands if c[1].id not in {x['id'] for x in segs[0]['units']}], M, f, today)
        if more: segs[0]['units'] += more; segs[0]['minutes'] += sum(x['minutes'] for x in more)
    segs += new
    if close and new: segs.append({'kind': 'self_test', 'minutes': 5, 'units': [u for s in new for u in s['units']]})
    return _session(t, segs)


def _papers(e: ExamIn) -> list:
    return [u for u in sorted(e.units, key=lambda u: u.position) if u.kind == 'past_exam' and not u.first_pass_done_at and u.mode != 'skip']


def _paper_minutes(u, f: dict) -> float:
    """Un tema d'esame: durata della prova più la correzione (150′ di default) [D]."""
    # Misurato in pagine o minuti, il tema è uno solo: si divide solo se l'unità conta i temi.
    return unit_minutes(u, f) / (max(1.0, u.size or 1) if u.size_unit == 'papers' else 1.0)


def _session(t: Timeline, segs: list[dict]) -> dict:
    return {'exam_id': t.exam.id, 'subject_id': t.exam.subject_id, 'exam': t.exam.title, 'phase': t.phase,
            'minutes': sum(s['minutes'] for s in segs), 'segments': segs}


# ---------------------------------------------------------------- piano completo

def _logged(logs: list[Log], subject_id: int, start: date, end: date) -> float:
    return sum(s.minutes for s in logs if s.subject_id == subject_id and start <= s.day < end)


def _queue_range(e: ExamIn, minutes: float, f: dict) -> dict | None:
    """Dove arriva la settimana: 'cap. 4 → metà cap. 5 (pp. 80–135)'."""
    first = last = None
    for u in sorted(e.units, key=lambda u: u.position):
        left = est_left(u, f)
        if left <= 0: continue
        if first is None: first = _amount_label(u, min(left, max(minutes, 1)), f)
        last = _amount_label(u, min(left, max(minutes, 1)), f)
        minutes -= left
        if minutes <= 0: break
    return {'from': first, 'to': last} if first else None


def _alloc(ev: Evaluation, eid: int) -> Allocation:
    """Quote col margine intatto se si può, altrimenti usando il margine (best effort se nemmeno così ci sta)."""
    return ev.tight if ev.feasible[eid] == 'green' else ev.loose


def _week(ev: Evaluation, state: dict, logs: list[Log], today: date, notices: list, prefs) -> dict:
    """Target settimanale per esame, congelato il lunedì (o al primo uso, o se cambiano le preferenze); a metà settimana
    cambia solo oltre la banda morta. Il lunedì non scende sotto il 90% della settimana prima, salvo piano infattibile [D]."""
    monday = _monday(today)
    week_days = [d for d in _days(today, monday + timedelta(7))]
    old = state.get('week') or {}
    fresh = old.get('start') != monday.isoformat()
    prev = old.get('exams', {}) if old.get('start') == (monday - timedelta(7)).isoformat() else {}
    out = {} if fresh else dict(old.get('exams', {}))
    for t in ev.tls:
        key = str(t.exam.id)
        alloc = _alloc(ev, t.exam.id)
        done = _logged(logs, t.exam.subject_id, monday, today + timedelta(1))
        days = {d.isoformat(): round(alloc.share[t.exam.id].get(d, 0.0)) for d in week_days}
        target = done + sum(days.values())
        low = done + sum(ev.loose.share[t.exam.id].get(d, 0.0) for d in week_days)
        cur = out.get(key)
        if cur is None:
            last = prev.get(str(t.exam.id), {}).get('target')
            if fresh and last and ev.feasible[t.exam.id] == 'green':
                room = done + sum(ev.cap(d) for d in week_days) - ev.used
                target = max(target, min(0.9 * last, room))
            out[key] = {'target': round(target), 'min': round(min(low, target)), 'days': days}
        elif abs(target - cur['target']) > DEADBAND * max(cur['target'], 30):
            notices.append({'code': 'target_changed', 'exam': t.exam.title, 'from': cur['target'], 'to': round(target)})
            out[key] = {'target': round(target), 'min': round(min(low, target)), 'days': {**cur['days'], **days}}
        else:
            out[key] = {**cur, 'days': {**{k: v for k, v in cur['days'].items() if k < today.isoformat()}, **days}}
    state['week'] = {'start': monday.isoformat(), 'exams': out}
    return out


def _jolly_days(ev: Evaluation, logs: list[Log], today: date, prefs, since: date) -> tuple[list[date], list[date]]:
    """Giorni di questa settimana con studio previsto ma nessuna sessione: i primi `jolly_per_week` sono jolly (nessun debito),
    gli altri si ridistribuiscono [E: riserve d'emergenza]."""
    studied = {s.day for s in logs}
    # Prima dell'avvio della tabella di marcia non c'era nulla da saltare.
    missed = [d for d in _days(max(_monday(today), since), today) if ev.cap(d) > 0 and d not in studied]
    return missed[:prefs.jolly_per_week], missed[prefs.jolly_per_week:]


def plan(exams: list[ExamIn], prefs, logs: list[Log], state: dict | None, today: date,
         minutes: int | None = None, energy: str | None = None) -> tuple[dict, dict]:
    """Tutto il piano per oggi: (risultato, nuovo stato). Stesso input, stesso output."""
    state = deepcopy(state or {})
    since = min((e.plan_start or today for e in exams), default=today)
    blocked = set(prefs.days_off) | {e.date for e in exams}
    rho = realization(prefs, logs, blocked, today, since, state.get('rho'))
    state['rho'] = {'week': _monday(today).isoformat(), 'values': rho}
    units = [u for e in exams for u in e.units]
    pace = pace_factors(units, logs, prefs, RECALL[prefs.recall_share])
    f = {s: v[0] for s, v in pace.items()}
    ev = evaluate(exams, prefs, rho, f, today, sum(s.minutes for s in logs if s.day == today))
    notices: list[dict] = []
    week = _week(ev, state, logs, today, notices, prefs)
    jolly, missed = _jolly_days(ev, logs, today, prefs, since)

    targets = {}
    for t in ev.tls:
        wk = week[str(t.exam.id)]
        monday = _monday(today)
        done_before = _logged(logs, t.exam.subject_id, monday, today + timedelta(1))
        absorbed = sum(wk['days'].get(d.isoformat(), 0) for d in jolly)
        alloc = _alloc(ev, t.exam.id)
        weights = {d: alloc.share[t.exam.id].get(d, 0.0) for d in _days(today, monday + timedelta(7))}
        total = sum(weights.values())
        remaining = max(0.0, wk['target'] - done_before - absorbed)
        targets[t.exam.id] = remaining * weights[today] / total if total else 0.0
        late = sum(max(0, wk['days'].get(d.isoformat(), 0) - _logged(logs, t.exam.subject_id, d, d + timedelta(1))) for d in missed)
        if late >= 10 and prefs.notify_level != 'low': notices.append({'code': 'redistributed', 'exam': t.exam.title, 'minutes': _r5(late)})
    if jolly: notices.append({'code': 'jolly', 'used': len(jolly), 'of': prefs.jolly_per_week})

    day = _day(ev, targets, prefs, f, logs, state, today, minutes, energy)
    status = [_status(t, ev, week, pace, logs, state, today, prefs, notices) for t in ev.tls]
    decision = _decision(ev, exams, prefs, rho, f, state, today, day)
    return {'today': today.isoformat(), 'rho': rho, 'day': day, 'exams': status, 'notices': notices, 'decision': decision}, state


def _day(ev: Evaluation, targets: dict, prefs, f, logs, state, today, minutes, energy) -> dict:
    """Suggerimento di oggi, congelato in `state['day']`: si rifà se cambia il tempo, l'energia o arriva una sessione."""
    logged_today = sum(s.minutes for s in logs if s.day == today)
    old = state.get('day') or {}
    same_day = old.get('date') == today.isoformat()
    if minutes is None and same_day: minutes = old.get('minutes')
    if energy is None and same_day: energy = old.get('energy')
    if same_day and old.get('minutes') == minutes and old.get('energy') == energy and old.get('logged') == logged_today and old.get('plan'):
        return old['plan']
    available = minutes if minutes is not None else round(ev.cap(today))
    M = max(0, available - logged_today)
    by_id = {t.exam.id: t for t in ev.tls}
    left = targets  # già al netto di quanto studiato oggi
    focus = ev.owner.get(today)
    reasons = []
    if focus is not None and focus in by_id: reasons.append({'code': 'focus_days', 'exam': by_id[focus].exam.title})
    cands = sorted((t for t in ev.tls if left[t.exam.id] >= 5 and (focus is None or t.exam.id == focus)),
                   key=lambda t: (-left[t.exam.id], t.exam.date, -t.exam.priority, t.exam.id))
    block = 25 if energy == 'low' else prefs.block
    plan_ = {'date': today.isoformat(), 'available': available, 'block': block, 'recommended': [], 'alternatives': [], 'reasons': reasons}
    if available <= 0 or ev.cap(today) <= 0 and minutes is None:
        plan_['rest'] = True
    total = min(M, sum(left[t.exam.id] for t in cands))
    if cands and 0 < total < 25: total = min(M, 25)
    picked = cands[:1]
    if prefs.max_subjects == 2 and len(cands) > 1 and total >= 120:
        a, b = left[cands[0].exam.id], left[cands[1].exam.id]
        if total * b / (a + b) >= 50: picked = cands[:2]
    split = {t.exam.id: left[t.exam.id] for t in picked}
    norm = sum(split.values()) or 1
    rec = []
    for t in picked:
        m = _r5(total * split[t.exam.id] / norm)
        # Fase finale di uno scritto: nei giorni in cui il tempo c'è, un tema d'esame completo anche oltre la quota [D].
        if t.phase == 'final' and t.exam.exam_type != 'oral' and _papers(t.exam) and len(picked) == 1:
            need = _paper_minutes(_papers(t.exam)[0], f) + 45  # + richiamo della fase finale
            if M >= need: m = max(m, int(need))
        if m >= 10: rec.append(build_session(t, m, prefs, f, today, energy))
        reasons.append({'code': 'final_phase' if t.phase == 'final' else 'quota', 'exam': t.exam.title, 'minutes': m,
                        'days_left': (t.exam.date - today).days})
    plan_['recommended'] = [s for s in rec if s['segments']]
    if plan_['recommended'] and prefs.weekly_cumulative and today.isoweekday() == prefs.cumulative_day: reasons.append({'code': 'cumulative'})
    if not plan_['recommended'] and not plan_.get('rest') and minutes is None and logged_today >= available > 0: reasons.append({'code': 'done_today', 'minutes': logged_today})
    elif not plan_['recommended'] and any(t.W1 > 0 for t in ev.tls) and not plan_.get('rest'): reasons.append({'code': 'ahead'})

    # Alternative: al massimo tre [E: Patall, 2-4 scelte]. "Scelgo io" è nell'interfaccia.
    alts = []
    main = picked[0] if picked else next((t for t in sorted(ev.tls, key=lambda t: (t.exam.date, t.exam.id)) if t.W1 > 0 or t.phase == 'final'), None)
    if main and M > 0:
        alts.append({'kind': 'minimal', 'sessions': [build_session(main, min(25, M), prefs, f, today, energy)]})
        rec_total = sum(s['minutes'] for s in plan_['recommended'])
        more = max(M, rec_total + block) if M > rec_total + 15 else rec_total + block
        alts.append({'kind': 'more', 'sessions': [build_session(main, more, prefs, f, today, energy)]})
    others = [t for t in sorted(ev.tls, key=lambda t: (t.exam.date, t.exam.id)) if t not in picked and (t.W1 > 0 or t.phase == 'final')
              and (focus is None or t.exam.id == focus)]
    if others and M > 0:
        alts.append({'kind': 'other', 'sessions': [build_session(others[0], max(25, min(M, block)), prefs, f, today, energy)]})
    stale = [t for t in ev.tls if t not in picked and any(u.first_pass_done_at for u in t.exam.units)
             and not any(s.subject_id == t.exam.subject_id and (today - s.day).days < 7 for s in logs)]
    if stale and M > 0:  # esame iniziato e fermo da una settimana: ripasso di mantenimento [D]
        alts.append({'kind': 'maintenance', 'sessions': [build_session(stale[0], 30, prefs, f, today, energy, recall_only=True)]})
    for t in picked:  # troppi capitoli urgenti: una sessione di richiamo dedicata invece di gonfiare ogni sessione [P: Anki, Cram Fighter]
        urgent = _recall_candidates(t.exam, today, t.phase == 'final')
        if sum(_recall_cost(u, f) for _, u in urgent) > 2 * 25:
            alts.insert(0, {'kind': 'recall', 'sessions': [build_session(t, 40, prefs, f, today, energy, recall_only=True)]})
    plan_['alternatives'] = [a for a in alts if a['sessions'][0]['segments']][:3]
    state['day'] = {'date': today.isoformat(), 'minutes': minutes, 'energy': energy, 'logged': logged_today, 'plan': plan_}
    return plan_


def _status(t: Timeline, ev: Evaluation, week: dict, pace: dict, logs, state, today, prefs, notices) -> dict:
    """Proiezione: data di fine della prima passata se studi le tue ore abituali, al 50% e all'80% [P: Evidence-Based Scheduling].
    Stato con isteresi: si cambia solo se lo stesso stato esce in due giorni diversi [D]."""
    eid = t.exam.id
    avail = {d: ev.tight.share[eid].get(d, 0.0) + ev.tight.residual.get(d, 0.0) for d in sorted(ev.tight.residual)
             if d not in t.exam.days_off and ev.owner.get(d, eid) == eid and d >= (t.exam.plan_start or today)}
    n_obs = pace.get(t.exam.subject_id, (1.0, 0))[1]
    units_left = [u for u in t.exam.units if est_left(u, {t.exam.subject_id: t.f}) > 0]
    weeks_left = max(1.0, (t.T1 - today).days / 7)
    sigma = sqrt(0.35 ** 2 / (3 + n_obs) + 0.35 ** 2 / max(1, len(units_left)) + 0.25 ** 2 / weeks_left)

    def finish(work: float) -> date | None:
        if work <= 0: return None
        acc = 0.0
        for d, c in avail.items():
            acc += c
            if acc >= work - 1e-6: return d
        return None  # non ci sta prima dell'esame

    t50, p80 = finish(t.W1), finish(t.W1 * exp(0.84 * sigma))
    if t.W1 <= 0: raw = 'ok'
    elif ev.feasible[eid] == 'red' or t50 is None or t50 >= t.T1: raw = 'risk'
    elif t50 < t.T1p and p80 is not None and p80 < t.T1: raw = 'ok'
    else: raw = 'tight'
    zones = state.setdefault('zone', {})
    z = zones.get(str(eid), {'cur': raw})
    if raw == z['cur']: z = {'cur': raw}
    elif z.get('pend') == raw and z.get('since', today.isoformat()) < today.isoformat(): z = {'cur': raw}
    elif z.get('pend') != raw: z = {**z, 'pend': raw, 'since': today.isoformat()}
    zones[str(eid)] = z
    week_key = _monday(today).isoformat()
    notified = state.setdefault('notified', {})
    if z['cur'] == 'tight' and notified.get(str(eid)) != week_key and prefs.notify_level != 'low':
        notices.append({'code': 'tight', 'exam': t.exam.title, 't50': t50.isoformat() if t50 else None, 'date': t.exam.date.isoformat()})
        notified[str(eid)] = week_key
    cap_before = sum(c for d, c in avail.items() if d < t.T1p)
    wk = week.get(str(eid), {})
    done_week = _logged(logs, t.exam.subject_id, _monday(today), today + timedelta(1))
    total = len([u for u in t.exam.units if u.kind != 'past_exam' and u.mode != 'skip'])
    return {
        'exam_id': eid, 'title': t.exam.title, 'subject_id': t.exam.subject_id, 'date': t.exam.date.isoformat(), 'phase': t.phase,
        'zone': z['cur'], 'feasible': ev.feasible[eid],
        't50': t50.isoformat() if t50 else None, 'p80': p80.isoformat() if p80 else None,
        'first_pass_end': t.T1p.isoformat(), 'final_start': t.T1.isoformat(),
        'ahead_days': (t.T1p - t50).days if t50 and t.W1 > 0 else None,
        'buffer_minutes': round(t.buffer), 'buffer_used': round(_clamp(max(0.0, t.W1 - cap_before) / t.buffer, 0, 1), 2) if t.buffer else 0,
        'work_left': round(t.W1), 'units_left': len(units_left), 'units_total': total,
        'week': {'target': wk.get('target', 0), 'min': wk.get('min', 0), 'done': round(done_week),
                 'range': _queue_range(t.exam, max(0.0, wk.get('target', 0) - done_week) * (1 - t.r), {t.exam.subject_id: t.f})},
        'pace': round(t.f, 2), 'pace_n': n_obs, 'initial_estimate': n_obs < 2,
        'minutes_per_page': round(M_PER['pages'] * t.f, 1),
    }


# ---------------------------------------------------------------- decisioni

def _deficit(ev: Evaluation, eid: int) -> float:
    return ev.loose.short.get(eid, 0.0)


def options(exams: list[ExamIn], prefs, rho, f, today: date, eid: int, used: float = 0.0) -> list[dict]:
    """Menu quando il piano non ci sta più: opzioni quantificate, ognuna verificata rieseguendo il motore. Mai scelte da sole [E: Horvitz]."""
    base = evaluate(exams, prefs, rho, f, today, used)
    deficit = _deficit(base, eid)
    if deficit <= 0: return []
    t = next(t for t in base.tls if t.exam.id == eid)
    fixed = lambda ev: ev.feasible.get(eid) != 'red' and not any(v == 'red' and base.feasible[k] != 'red' for k, v in ev.feasible.items())
    out = []
    study_days = [d for d in _days(today, t.T1) if base.cap(d) > 0]
    mean_rho = sum(rho) / 7
    if study_days:  # A. più tempo
        extra = _r5(deficit / len(study_days) / mean_rho + 2.5)
        active = sum(1 for x in prefs.week if x != 'off')
        hours = round(prefs.weekly_hours + extra * active / 60, 1)
        p2 = prefs.model_copy(update={'weekly_hours': hours, 'preset': 'custom'})
        if fixed(evaluate(exams, p2, rho, f, today, used)):
            out.append({'key': 'more_time', 'minutes': extra, 'weekly_hours': hours, 'apply': {'prefs': {'weekly_hours': hours, 'preset': 'custom'}}})
    for wd in range(7):  # A2. un giorno libero in più di studio
        if prefs.week[wd] != 'off': continue
        week = list(prefs.week); week[wd] = 'normal'
        p2 = prefs.model_copy(update={'week': week, 'preset': 'custom'})
        if fixed(evaluate(exams, p2, rho, f, today, used)):
            out.append({'key': f'add_day_{wd}', 'weekday': wd, 'apply': {'prefs': {'week': week, 'preset': 'custom'}}}); break
    p2 = prefs.model_copy(update={'final_phase': 'short', 'recall_share': 'light'})  # B. meno ripasso
    if (prefs.final_phase, prefs.recall_share) != ('short', 'light'):
        ex2 = [replace(e, final_days=None) if e.id == eid else e for e in exams]
        ev2 = evaluate(ex2, p2, rho, f, today, used)
        if fixed(ev2):
            t2 = next(x for x in ev2.tls if x.exam.id == eid)
            out.append({'key': 'less_review', 'final_days': len([d for d in t.days if d >= t.T1]),
                        'final_days_after': len([d for d in t2.days if d >= t2.T1]),
                        'apply': {'prefs': {'final_phase': 'short', 'recall_share': 'light'}, 'exam': {'final_days': None}}})
    # C. alleggerire il programma: unità non core e non iniziate, prima la lettura veloce poi il salto; l'ordine resta [D]
    value = {'core': 3, 'normal': 2, 'extra': 1}
    pool = sorted((u for u in t.exam.units if u.importance != 'core' and u.progress == 0 and not u.first_pass_done_at
                   and u.mode == 'full' and u.kind != 'past_exam'), key=lambda u: (value[u.importance], -u.position))
    changes, saved, units = {}, 0.0, list(t.exam.units)
    for u in pool:
        mode = 'skip' if u.importance == 'extra' else 'light'
        saved += unit_minutes(u, f) * (1 if mode == 'skip' else 1 - LIGHT) / (1 - t.r)
        changes[u.id] = mode
        if saved >= deficit: break
    if changes and saved >= deficit:
        ex2 = [replace(e, units=tuple(replace(u, mode=changes.get(u.id, u.mode)) for u in e.units)) if e.id == eid else e for e in exams]
        if fixed(evaluate(ex2, prefs, rho, f, today, used)):
            out.append({'key': 'lighten', 'hours': round(saved / 60, 1),
                        'units': [{'id': u.id, 'title': u.title, 'mode': changes[u.id]} for u in t.exam.units if u.id in changes],
                        'apply': {'units': {str(k): {'mode': v} for k, v in changes.items()}}})
    for alt in sorted(d for d in t.exam.alt_dates if d > t.exam.date):  # D. appello successivo
        ex2 = [replace(e, date=alt) if e.id == eid else e for e in exams]
        if fixed(evaluate(ex2, prefs, rho, f, today, used)):
            out.append({'key': 'move_exam', 'date': alt.isoformat(), 'apply': {'exam': {'exam_date': alt.isoformat()}}}); break
    if len(exams) > 1:  # E. altra modalità con più esami
        mode = 'parallel' if prefs.multi_exam_mode == 'focus' else 'focus'
        if fixed(evaluate(exams, prefs.model_copy(update={'multi_exam_mode': mode}), rho, f, today, used)):
            out.append({'key': 'switch_mode', 'mode': mode, 'apply': {'prefs': {'multi_exam_mode': mode}}})
    # Consigliata [D]: più tempo se basta ≤ 20% di una giornata tipica, altrimenti l'appello successivo, altrimenti alleggerire.
    typical = sum(base.cap(d) for d in study_days) / len(study_days) if study_days else 0
    rec = next((o for o in out if o['key'] == 'more_time' and o['minutes'] <= 0.2 * typical), None) \
        or next((o for o in out if o['key'] == 'move_exam'), None) or next((o for o in out if o['key'] == 'lighten'), None) \
        or (out[0] if out else None)
    for o in out: o['recommended'] = o is rec
    return out


def _decision(ev, exams, prefs, rho, f, state, today, day) -> dict | None:
    """Si chiede qualcosa solo se il piano è infattibile da due giorni o se un'unità resta ferma da tre [E: Horvitz]."""
    dismissed = state.setdefault('dismissed', {})
    for t in sorted(ev.tls, key=lambda t: (t.exam.date, t.exam.id)):
        eid = t.exam.id
        if state.get('zone', {}).get(str(eid), {}).get('cur') != 'risk' or ev.feasible[eid] != 'red': continue
        deficit = _deficit(ev, eid)
        d = dismissed.get(str(eid))
        if d and d['week'] == _monday(today).isoformat() and deficit <= 1.2 * d['deficit']: continue
        opts = options(exams, prefs, rho, f, today, eid, ev.used)
        return {'kind': 'infeasible', 'exam_id': eid, 'exam': t.exam.title, 'deficit_minutes': round(deficit), 'options': opts}
    # Unità bloccata: suggerita e mai avanzata per 3 giorni.
    stuck = state.setdefault('stuck', {})
    for s in day.get('recommended', []):
        new = next((x['units'][0] for x in s['segments'] if x['kind'] in ('new', 'exercises')), None)
        if not new: continue
        unit = next(u for e in exams for u in e.units if u.id == new['id'])
        key, cur = str(s['exam_id']), {'unit': unit.id, 'progress': unit.progress}
        old = stuck.get(key)
        if not old or (old['unit'], old['progress']) != (cur['unit'], cur['progress']):
            stuck[key] = {**cur, 'since': today.isoformat()}; continue
        if (today - date.fromisoformat(old['since'])).days < 3: continue
        d = dismissed.get(key)
        if d and d['week'] == _monday(today).isoformat(): continue  # "Non ora": fino alla settimana dopo
        queue = sorted((u for u in next(e for e in exams if e.id == s['exam_id']).units if est_left(u, f) > 0), key=lambda u: u.position)
        nxt = next((u for u in queue if u.position > unit.position), None)
        opts = []
        if nxt: opts.append({'key': 'later', 'apply': {'units': {str(unit.id): {'position': nxt.position}, str(nxt.id): {'position': unit.position}}}})
        opts += [{'key': 'light', 'apply': {'units': {str(unit.id): {'mode': 'light'}}}},
                 {'key': 'extra', 'apply': {'units': {str(unit.id): {'importance': 'extra', 'mode': 'skip'}}}},
                 {'key': 'keep', 'apply': {'stuck_reset': key}}]
        return {'kind': 'stuck', 'exam_id': s['exam_id'], 'exam': s['exam'], 'unit': {'id': unit.id, 'title': unit.title}, 'options': opts}
    return None


def difficulty_hint(u, minutes: float, f: dict) -> int | None:
    """A prima passata finita: se ha richiesto ≥ 1,5× il previsto propone "difficile", ≤ 0,6× "facile". Solo proposta [E: autonomia].
    I capitoli futuri non si ristimano uno per uno: si muove solo il ritmo della materia."""
    if not minutes or u.size is None: return None
    ratio = minutes / unit_minutes(u, f)
    if ratio >= 1.5 and u.difficulty < 3: return 3
    if ratio <= 0.6 and u.difficulty > 1: return 1
    return None
