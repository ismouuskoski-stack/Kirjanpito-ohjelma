"""Saldot ja pääkirjan rivit suoraan vienneistä."""


def saldo(db, tili, pvm):
    """Tilin saldo päivän pvm lopussa senteinä, debet − kredit.
    Tase-tileillä kertymä alusta; tulostileillä kuluvan tilikauden alusta."""
    t = db.execute('SELECT tyyppi FROM tili WHERE numero = ?', (str(tili),)).fetchone()
    if t is None:
        raise KeyError('tiliä %s ei ole' % tili)
    alku = '0000-01-01'
    if t['tyyppi'] in ('tuotto', 'kulu'):
        k = db.execute('SELECT alku FROM tilikausi WHERE alku <= ? AND loppu >= ?', (pvm, pvm)).fetchone()
        alku = k['alku'] if k else pvm
    r = db.execute('SELECT COALESCE(SUM(v.debet - v.kredit), 0) FROM vienti v JOIN tosite t ON t.id = v.tosite_id'
                   ' WHERE v.tili = ? AND t.pvm >= ? AND t.pvm <= ?', (str(tili), alku, pvm)).fetchone()
    return r[0]


def saldot(db, pvm):
    """Kaikkien tilien saldot {tili: sentit}, nollasaldot pois."""
    out = {}
    for t in db.execute('SELECT numero FROM tili ORDER BY numero').fetchall():
        s = saldo(db, t['numero'], pvm)
        if s:
            out[t['numero']] = s
    return out


def paakirja(db, tili, alku, loppu):
    """Tilin viennit aikajärjestyksessä juoksevan saldon kanssa."""
    avaava = saldo(db, tili, _edellinen_paiva(alku))
    t = db.execute('SELECT tyyppi FROM tili WHERE numero = ?', (str(tili),)).fetchone()
    if t['tyyppi'] in ('tuotto', 'kulu'):
        k = db.execute('SELECT alku FROM tilikausi WHERE alku <= ? AND loppu >= ?', (alku, alku)).fetchone()
        if k and k['alku'] == alku:
            avaava = 0
    rivit, juokseva = [], avaava
    for r in db.execute('SELECT t.pvm, t.tilikausi_id, t.numero, t.selite AS tselite, v.selite, v.debet, v.kredit'
                        ' FROM vienti v JOIN tosite t ON t.id = v.tosite_id'
                        ' WHERE v.tili = ? AND t.pvm >= ? AND t.pvm <= ? ORDER BY t.pvm, t.numero, v.rivi',
                        (str(tili), alku, loppu)):
        juokseva += r['debet'] - r['kredit']
        rivit.append(dict(r, saldo=juokseva))
    return avaava, rivit


def _edellinen_paiva(pvm):
    import datetime
    return (datetime.date.fromisoformat(pvm) - datetime.timedelta(days=1)).isoformat()


def tase_tasmaa(db, pvm):
    """Kaikkien tilien saldojen summa on nolla, kun tulostilien tulos on mukana."""
    r = db.execute('SELECT COALESCE(SUM(v.debet - v.kredit), 0) FROM vienti v JOIN tosite t ON t.id = v.tosite_id'
                   ' WHERE t.pvm <= ?', (pvm,)).fetchone()
    return r[0] == 0
