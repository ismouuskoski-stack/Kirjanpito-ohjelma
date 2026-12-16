"""Kuukausien ja tilikausien lukitus. Lukitusta ei voi purkaa."""
import datetime

from .kirjaus import KirjausVirhe
from .tarkistus import tarkista


def _nyt():
    return datetime.datetime.now().isoformat(timespec='seconds')


def lukitse_kuukausi(db, kuukausi):
    """Lukitsee kuukauden (vvvv-kk). Lukittuun kuukauteen ei voi enää kirjata."""
    datetime.date.fromisoformat(kuukausi + '-01')
    virheet = tarkista(db)
    if virheet:
        raise KirjausVirhe('kirjanpidossa on virheitä, kuukautta ei lukittu: ' + '; '.join(virheet))
    with db:
        db.execute("INSERT INTO kausi (kuukausi, tila, muutettu) VALUES (?, 'lukittu', ?)"
                   " ON CONFLICT(kuukausi) DO UPDATE SET tila = 'lukittu', muutettu = excluded.muutettu",
                   (kuukausi, _nyt()))


def lukitse_tilikausi(db, tilikausi_id):
    """Lukitsee tilikauden tilinpäätöksen jälkeen. Kaikki sen kuukaudet lukitaan samalla."""
    kausi = db.execute('SELECT * FROM tilikausi WHERE id = ?', (tilikausi_id,)).fetchone()
    if kausi is None:
        raise KirjausVirhe('tilikautta %s ei ole' % tilikausi_id)
    if kausi['tila'] == 'lukittu':
        return
    virheet = tarkista(db)
    if virheet:
        raise KirjausVirhe('kirjanpidossa on virheitä, tilikautta ei lukittu: ' + '; '.join(virheet))
    a = datetime.date.fromisoformat(kausi['alku']).replace(day=1)
    b = datetime.date.fromisoformat(kausi['loppu'])
    with db:
        while a <= b:
            db.execute("INSERT INTO kausi (kuukausi, tila, muutettu) VALUES (?, 'lukittu', ?)"
                       " ON CONFLICT(kuukausi) DO UPDATE SET tila = 'lukittu', muutettu = excluded.muutettu"
                       " WHERE tila <> 'lukittu'", (a.isoformat()[:7], _nyt()))
            a = (a + datetime.timedelta(days=32)).replace(day=1)
        db.execute("UPDATE tilikausi SET tila = 'lukittu', lukittu_aika = ? WHERE id = ?", (_nyt(), tilikausi_id))
