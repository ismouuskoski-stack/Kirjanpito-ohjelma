"""Kirjanpidon eheystarkistukset. Palauttavat listan virheistä; tyhjä lista = kunnossa."""
import os

from .kirjaus import ALKUTARKISTE, laske_tarkiste, tiedoston_sha256


def tarkista(db, liitteet=False):
    virheet = []
    tositteet = db.execute('SELECT * FROM tosite ORDER BY id').fetchall()

    # 1. Tarkisteketju: jokainen tosite viittaa edelliseen ja sen sisältö vastaa tarkistetta.
    edellinen = ALKUTARKISTE
    for t in tositteet:
        viennit = db.execute('SELECT rivi, tili, debet, kredit, selite FROM vienti WHERE tosite_id = ? ORDER BY rivi',
                             (t['id'],)).fetchall()
        if t['edellinen_tarkiste'] != edellinen:
            virheet.append('tosite %s: ketju katkeaa (edellinen tosite poistettu tai muutettu)' % _nimi(t))
        if laske_tarkiste(t['edellinen_tarkiste'], t, viennit) != t['tarkiste']:
            virheet.append('tosite %s: sisältö ei vastaa tarkistetta (muutettu kirjauksen jälkeen)' % _nimi(t))
        edellinen = t['tarkiste']

        # 2. Debet = kredit.
        sd = sum(v['debet'] for v in viennit)
        sk = sum(v['kredit'] for v in viennit)
        if sd != sk or len(viennit) < 2:
            virheet.append('tosite %s: debet %d ja kredit %d snt eivät täsmää' % (_nimi(t), sd, sk))

        # 3. Päivämäärä tilikauden sisällä.
        k = db.execute('SELECT alku, loppu FROM tilikausi WHERE id = ?', (t['tilikausi_id'],)).fetchone()
        if k is None or not (k['alku'] <= t['pvm'] <= k['loppu']):
            virheet.append('tosite %s: päivämäärä %s ei ole tilikaudella' % (_nimi(t), t['pvm']))

        # 4. Liitteen sisältö ennallaan (vapaaehtoinen, koska liitteet voivat olla iCloudissa lataamatta).
        if liitteet and t['liite']:
            if not os.path.exists(t['liite']):
                virheet.append('tosite %s: liite puuttuu: %s' % (_nimi(t), t['liite']))
            elif tiedoston_sha256(t['liite']) != t['liite_sha256']:
                virheet.append('tosite %s: liitettä on muutettu kirjauksen jälkeen' % _nimi(t))

    # 5. Numerointi aukoton tilikausittain.
    for k in db.execute('SELECT id, alku FROM tilikausi'):
        numerot = [r[0] for r in db.execute('SELECT numero FROM tosite WHERE tilikausi_id = ? ORDER BY numero',
                                            (k['id'],))]
        if numerot != list(range(1, len(numerot) + 1)):
            virheet.append('tilikausi %s: tositenumeroinnissa on aukko' % k['alku'])

    # 6. Viennit ilman tositetta.
    orvot = db.execute('SELECT COUNT(*) FROM vienti WHERE tosite_id NOT IN (SELECT id FROM tosite)').fetchone()[0]
    if orvot:
        virheet.append('%d vientiä ilman tositetta' % orvot)
    return virheet


def _nimi(t):
    return '%s/%s (%s)' % (t['tilikausi_id'], t['numero'], t['pvm'])
