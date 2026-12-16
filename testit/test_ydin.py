"""Ytimen testit keksityillä luvuilla. Ei yhtiöiden oikeita tietoja."""
import os
import sqlite3
import tempfile
import unittest

import kp
from kp.raha import euroina, sentteina

YT = '1234567-8'


class Pohja(unittest.TestCase):
    def setUp(self):
        self.hakemisto = tempfile.TemporaryDirectory()
        self.polku = os.path.join(self.hakemisto.name, 'kirjanpito.sqlite')
        self.db = kp.luo(self.polku, 'Testi Oy', YT)
        for numero, nimi, tyyppi in [('1910', 'Pankkitili', 'vastaavaa'), ('1141', 'Asunto-osakkeet', 'vastaavaa'),
                                     ('2001', 'Osakepääoma', 'vastattavaa'), ('3765', 'Osingot', 'tuotto'),
                                     ('3801', 'Vuokratuotot', 'tuotto'), ('6900', 'Muut kulut', 'kulu')]:
            kp.lisaa_tili(self.db, numero, nimi, tyyppi)
        self.k2026 = kp.lisaa_tilikausi(self.db, '2026-01-01', '2026-12-31')
        self.k2027 = kp.lisaa_tilikausi(self.db, '2027-01-01', '2027-12-31')

    def tearDown(self):
        self.db.close()
        self.hakemisto.cleanup()

    def vuokra(self, pvm='2027-01-15', summa='750,00', avain=None):
        return kp.kirjaa(self.db, pvm, 'Vuokra tammikuu', [
            {'tili': '1910', 'debet': summa}, {'tili': '3801', 'kredit': summa}], laji='PT', avain=avain)


class Raha(unittest.TestCase):
    def test_muunnokset(self):
        self.assertEqual(sentteina('1 234,56'), 123456)
        self.assertEqual(sentteina('1.234,56'), 123456)
        self.assertEqual(sentteina('12.5'), 1250)
        self.assertEqual(sentteina(0.1), 10)
        self.assertEqual(sentteina(None), 0)
        self.assertEqual(euroina(-123456), '-1 234,56')
        with self.assertRaises(ValueError):
            sentteina('1,234')


class Kirjaus(Pohja):
    def test_kirjaus_ja_saldo(self):
        self.vuokra()
        self.assertEqual(kp.saldo(self.db, '1910', '2027-01-31'), 75000)
        self.assertEqual(kp.saldo(self.db, '3801', '2027-01-31'), -75000)
        self.assertEqual(kp.tarkista(self.db), [])

    def test_debet_kredit_ei_tasmaa(self):
        with self.assertRaises(kp.KirjausVirhe):
            kp.kirjaa(self.db, '2027-01-15', 'Väärä', [{'tili': '1910', 'debet': '10'}, {'tili': '3801', 'kredit': '9,99'}])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM tosite').fetchone()[0], 0)

    def test_tuntematon_tili(self):
        with self.assertRaises(kp.KirjausVirhe):
            kp.kirjaa(self.db, '2027-01-15', 'x', [{'tili': '9999', 'debet': '1'}, {'tili': '3801', 'kredit': '1'}])

    def test_ei_tilikautta(self):
        with self.assertRaises(kp.KirjausVirhe):
            self.vuokra(pvm='2028-01-02')

    def test_sama_avain_ei_tuplaannu(self):
        self.assertIsNotNone(self.vuokra(avain='op-2027-01-15-1'))
        self.assertIsNone(self.vuokra(avain='op-2027-01-15-1'))
        self.assertEqual(kp.saldo(self.db, '1910', '2027-12-31'), 75000)

    def test_numerointi_tilikausittain(self):
        self.vuokra('2026-12-15'); self.vuokra('2027-01-15'); self.vuokra('2027-02-15')
        rivit = self.db.execute('SELECT tilikausi_id, numero FROM tosite ORDER BY id').fetchall()
        self.assertEqual([tuple(r) for r in rivit], [(self.k2026, 1), (self.k2027, 1), (self.k2027, 2)])

    def test_tulostilin_saldo_alkaa_tilikaudesta(self):
        self.vuokra('2026-12-15')
        self.vuokra('2027-01-15')
        self.assertEqual(kp.saldo(self.db, '3801', '2027-12-31'), -75000)
        self.assertEqual(kp.saldo(self.db, '1910', '2027-12-31'), 150000)

    def test_paakirja(self):
        self.vuokra('2027-01-15'); self.vuokra('2027-02-15')
        avaava, rivit = kp.paakirja(self.db, '1910', '2027-02-01', '2027-02-28')
        self.assertEqual(avaava, 75000)
        self.assertEqual(rivit[-1]['saldo'], 150000)


class Muuttumattomuus(Pohja):
    def test_vientia_ei_voi_muuttaa_eika_poistaa(self):
        self.vuokra()
        for sql in ('UPDATE vienti SET debet = 1 WHERE rivi = 1', 'DELETE FROM vienti',
                    "UPDATE tosite SET selite = 'x'", 'DELETE FROM tosite'):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.db.execute(sql)

    def test_suora_muutos_paljastuu(self):
        self.vuokra(); self.vuokra('2027-02-15')
        self.db.execute('DROP TRIGGER vienti_ei_muuteta')
        self.db.execute("UPDATE vienti SET debet = 70000 WHERE tosite_id = 1 AND rivi = 1")
        self.db.execute("UPDATE vienti SET kredit = 70000 WHERE tosite_id = 1 AND rivi = 2")
        self.db.commit()
        virheet = kp.tarkista(self.db)
        self.assertTrue(any('ei vastaa tarkistetta' in v for v in virheet), virheet)

    def test_poisto_paljastuu(self):
        self.vuokra(); self.vuokra('2027-02-15'); self.vuokra('2027-03-15')
        self.db.execute('DROP TRIGGER tosite_ei_poisteta')
        self.db.execute('DROP TRIGGER vienti_ei_poisteta')
        self.db.execute('DELETE FROM vienti WHERE tosite_id = 2')
        self.db.execute('DELETE FROM tosite WHERE id = 2')
        self.db.commit()
        virheet = kp.tarkista(self.db)
        self.assertTrue(any('ketju katkeaa' in v for v in virheet), virheet)
        self.assertTrue(any('aukko' in v for v in virheet), virheet)

    def test_oikaisu(self):
        t = self.vuokra()
        kp.oikaise(self.db, t, '2027-01-20', 'Väärä vuokrakirjaus')
        self.assertEqual(kp.saldo(self.db, '1910', '2027-01-31'), 0)
        with self.assertRaises(kp.KirjausVirhe):
            kp.oikaise(self.db, t, '2027-01-21', 'Toinen kerta')
        self.assertEqual(kp.tarkista(self.db), [])


class Lukitus(Pohja):
    def test_lukittuun_kuukauteen_ei_kirjata(self):
        self.vuokra('2027-01-15')
        kp.lukitse_kuukausi(self.db, '2027-01')
        with self.assertRaises(kp.KirjausVirhe):
            self.vuokra('2027-01-31')
        self.vuokra('2027-02-01')

    def test_lukitusta_ei_pureta(self):
        kp.lukitse_kuukausi(self.db, '2027-01')
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE kausi SET tila = 'tasmaytetty'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute('DELETE FROM kausi')

    def test_tietokantakin_estaa_kirjauksen_lukittuun(self):
        kp.lukitse_kuukausi(self.db, '2027-01')
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("INSERT INTO tosite (tilikausi_id, numero, laji, pvm, selite, kirjattu,"
                            " edellinen_tarkiste, tarkiste) VALUES (?, 1, 'MU', '2027-01-05', 'x', 'x', 'x', 'y')",
                            (self.k2027,))

    def test_tilikauden_lukitus(self):
        self.vuokra('2026-06-15')
        kp.lukitse_tilikausi(self.db, self.k2026)
        with self.assertRaises(kp.KirjausVirhe):
            self.vuokra('2026-12-31')
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE tilikausi SET tila = 'avoin' WHERE id = ?", (self.k2026,))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM kausi WHERE kuukausi LIKE '2026-%'").fetchone()[0], 12)

    def test_virheellista_kirjanpitoa_ei_lukita(self):
        self.vuokra('2027-01-15')
        self.db.execute('DROP TRIGGER vienti_ei_muuteta')
        self.db.execute('UPDATE vienti SET debet = 1 WHERE rivi = 1')
        self.db.commit()
        with self.assertRaises(kp.KirjausVirhe):
            kp.lukitse_kuukausi(self.db, '2027-01')


class Yhtioraja(Pohja):
    def test_vaara_ytunnus(self):
        with self.assertRaises(kp.YhtioVirhe):
            kp.avaa(self.polku, '7654321-0')

    def test_ei_korvaa_olemassa_olevaa(self):
        with self.assertRaises(FileExistsError):
            kp.luo(self.polku, 'Toinen Oy', '7654321-0')


class Liite(Pohja):
    def test_liitteen_muutos_paljastuu(self):
        polku = os.path.join(self.hakemisto.name, 'kuitti.pdf')
        with open(polku, 'wb') as f:
            f.write(b'%PDF-1.4 testi')
        kp.kirjaa(self.db, '2027-01-15', 'Pankkikulu', [{'tili': '6900', 'debet': '5'}, {'tili': '1910', 'kredit': '5'}],
                  liite=polku)
        self.assertEqual(kp.tarkista(self.db, liitteet=True), [])
        with open(polku, 'ab') as f:
            f.write(b' muutettu')
        self.assertTrue(kp.tarkista(self.db, liitteet=True))


if __name__ == '__main__':
    unittest.main()
