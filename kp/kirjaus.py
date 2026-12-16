"""Tositteiden kirjaus, tilikartta ja tilikaudet."""
import datetime
import hashlib
import json
import os
import sqlite3

from .raha import sentteina

ALKUTARKISTE = '0' * 64


class KirjausVirhe(Exception):
    """Tositetta ei kirjattu. Tietokanta on ennallaan."""


def _nyt():
    return datetime.datetime.now().isoformat(timespec='seconds')


def _pvm(teksti):
    try:
        return datetime.date.fromisoformat(str(teksti)).isoformat()
    except ValueError:
        raise KirjausVirhe('päivämäärä ei ole muotoa vvvv-kk-pp: %r' % (teksti,))


# --- tilikartta ja tilikaudet ---

def lisaa_tili(db, numero, nimi, tyyppi):
    with db:
        db.execute('INSERT INTO tili (numero, nimi, tyyppi) VALUES (?, ?, ?)', (str(numero), nimi, tyyppi))


def lisaa_tilikausi(db, alku, loppu):
    alku, loppu = _pvm(alku), _pvm(loppu)
    paallekkain = db.execute('SELECT alku, loppu FROM tilikausi WHERE alku <= ? AND loppu >= ?',
                             (loppu, alku)).fetchone()
    if paallekkain:
        raise KirjausVirhe('tilikausi menee päällekkäin kauden %s–%s kanssa' % tuple(paallekkain))
    with db:
        cur = db.execute('INSERT INTO tilikausi (alku, loppu) VALUES (?, ?)', (alku, loppu))
    return cur.lastrowid


def tilikausi_pvm(db, pvm):
    rivi = db.execute('SELECT * FROM tilikausi WHERE alku <= ? AND loppu >= ?', (pvm, pvm)).fetchone()
    if rivi is None:
        raise KirjausVirhe('päivälle %s ei ole tilikautta' % pvm)
    return rivi


# --- tarkiste ---

def tositteen_sisalto(tosite, viennit):
    """Kanoninen esitys, josta tarkiste lasketaan. Muutos mihin tahansa kenttään muuttaa tarkisteen."""
    kentat = ('tilikausi_id', 'numero', 'laji', 'pvm', 'selite', 'avain', 'liite', 'liite_sha256',
              'lahde', 'passeli_nro', 'oikaisee_id', 'kirjattu')
    return json.dumps({
        'tosite': {k: tosite[k] for k in kentat},
        'viennit': [[v['rivi'], v['tili'], v['debet'], v['kredit'], v['selite']] for v in viennit],
    }, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def laske_tarkiste(edellinen, tosite, viennit):
    return hashlib.sha256((edellinen + '\n' + tositteen_sisalto(tosite, viennit)).encode('utf-8')).hexdigest()


def viimeisin_tarkiste(db):
    rivi = db.execute('SELECT tarkiste FROM tosite ORDER BY id DESC LIMIT 1').fetchone()
    return rivi['tarkiste'] if rivi else ALKUTARKISTE


def tiedoston_sha256(polku):
    h = hashlib.sha256()
    with open(polku, 'rb') as f:
        for pala in iter(lambda: f.read(1 << 20), b''):
            h.update(pala)
    return h.hexdigest()


# --- kirjaus ---

def kirjaa(db, pvm, selite, viennit, laji='MU', avain=None, liite=None, lahde=None,
           passeli_nro=None, oikaisee_id=None):
    """Kirjaa yhden tositteen. viennit = lista sanakirjoja: tili, debet tai kredit, selite.

    Palauttaa tositteen id:n, tai None jos sama avain on jo kirjattu (ei tuplakirjausta).
    Virheessä mitään ei kirjata."""
    pvm = _pvm(pvm)
    if not selite or not str(selite).strip():
        raise KirjausVirhe('tositteelta puuttuu selite')
    if avain is not None:
        if db.execute('SELECT 1 FROM tosite WHERE avain = ?', (avain,)).fetchone():
            return None
    if not viennit or len(viennit) < 2:
        raise KirjausVirhe('tositteella pitää olla vähintään kaksi vientiä')

    rivit = []
    for i, v in enumerate(viennit, 1):
        tili = str(v.get('tili') or '').strip()
        if not tili:
            raise KirjausVirhe('vientirivillä %d ei ole tiliä' % i)
        t = db.execute('SELECT poistettu FROM tili WHERE numero = ?', (tili,)).fetchone()
        if t is None:
            raise KirjausVirhe('tiliä %s ei ole tilikartassa' % tili)
        if t['poistettu']:
            raise KirjausVirhe('tili %s on poistettu käytöstä' % tili)
        debet, kredit = sentteina(v.get('debet')), sentteina(v.get('kredit'))
        if debet < 0 or kredit < 0:
            raise KirjausVirhe('rivillä %d on negatiivinen summa; käytä vastakkaista puolta' % i)
        if (debet == 0) == (kredit == 0):
            raise KirjausVirhe('rivillä %d pitää olla joko debet tai kredit' % i)
        rivit.append({'rivi': i, 'tili': tili, 'debet': debet, 'kredit': kredit,
                      'selite': v.get('selite') or None})
    sd, sk = sum(r['debet'] for r in rivit), sum(r['kredit'] for r in rivit)
    if sd != sk:
        raise KirjausVirhe('debet %d snt ja kredit %d snt eivät täsmää' % (sd, sk))

    kausi = tilikausi_pvm(db, pvm)
    if kausi['tila'] == 'lukittu':
        raise KirjausVirhe('tilikausi %s–%s on lukittu' % (kausi['alku'], kausi['loppu']))
    if db.execute("SELECT 1 FROM kausi WHERE kuukausi = ? AND tila = 'lukittu'", (pvm[:7],)).fetchone():
        raise KirjausVirhe('kuukausi %s on lukittu' % pvm[:7])

    liite_sha = None
    if liite:
        if not os.path.exists(liite):
            raise KirjausVirhe('liitettä ei löydy: %s' % liite)
        liite_sha = tiedoston_sha256(liite)

    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            numero = db.execute('SELECT COALESCE(MAX(numero), 0) + 1 FROM tosite WHERE tilikausi_id = ?',
                                (kausi['id'],)).fetchone()[0]
            tosite = {'tilikausi_id': kausi['id'], 'numero': numero, 'laji': laji, 'pvm': pvm,
                      'selite': str(selite).strip(), 'avain': avain, 'liite': liite, 'liite_sha256': liite_sha,
                      'lahde': lahde, 'passeli_nro': passeli_nro, 'oikaisee_id': oikaisee_id, 'kirjattu': _nyt()}
            edellinen = viimeisin_tarkiste(db)
            tosite['edellinen_tarkiste'] = edellinen
            tosite['tarkiste'] = laske_tarkiste(edellinen, tosite, rivit)
            cur = db.execute(
                'INSERT INTO tosite (tilikausi_id, numero, laji, pvm, selite, avain, liite, liite_sha256, lahde,'
                ' passeli_nro, oikaisee_id, kirjattu, edellinen_tarkiste, tarkiste)'
                ' VALUES (:tilikausi_id, :numero, :laji, :pvm, :selite, :avain, :liite, :liite_sha256, :lahde,'
                ' :passeli_nro, :oikaisee_id, :kirjattu, :edellinen_tarkiste, :tarkiste)', tosite)
            tid = cur.lastrowid
            db.executemany('INSERT INTO vienti (tosite_id, rivi, tili, debet, kredit, selite)'
                           ' VALUES (?, ?, ?, ?, ?, ?)',
                           [(tid, r['rivi'], r['tili'], r['debet'], r['kredit'], r['selite']) for r in rivit])
    except sqlite3.DatabaseError as e:
        raise KirjausVirhe(str(e))
    return tid


def oikaise(db, tosite_id, pvm, selite):
    """Kirjaa oikaisutositteen, joka kumoaa annetun tositteen viennit vastakkaisilla puolilla."""
    alkup = db.execute('SELECT * FROM tosite WHERE id = ?', (tosite_id,)).fetchone()
    if alkup is None:
        raise KirjausVirhe('tositetta %s ei ole' % tosite_id)
    if db.execute('SELECT 1 FROM tosite WHERE oikaisee_id = ?', (tosite_id,)).fetchone():
        raise KirjausVirhe('tosite %s on jo oikaistu' % tosite_id)
    viennit = [{'tili': v['tili'], 'debet': v['kredit'], 'kredit': v['debet'], 'selite': v['selite']}
               for v in db.execute('SELECT * FROM vienti WHERE tosite_id = ? ORDER BY rivi', (tosite_id,))]
    return kirjaa(db, pvm, selite, viennit, laji='OI', oikaisee_id=tosite_id,
                  lahde='oikaisu tositteelle %s' % alkup['numero'])
