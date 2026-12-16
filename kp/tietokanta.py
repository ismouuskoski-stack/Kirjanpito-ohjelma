"""Tietokanta: yksi SQLite-tiedosto per yhtiö.

Tositteet ja viennit ovat vain lisättäviä: tietokannan liipaisimet estävät niiden
muuttamisen ja poistamisen. Virhe korjataan uudella oikaisutositteella."""
import sqlite3

VERSIO = 1

SKEEMA = """
CREATE TABLE yhtio (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nimi TEXT NOT NULL,
    ytunnus TEXT NOT NULL,
    skeemaversio INTEGER NOT NULL
);
CREATE TABLE tili (
    numero TEXT PRIMARY KEY,
    nimi TEXT NOT NULL,
    tyyppi TEXT NOT NULL CHECK (tyyppi IN ('vastaavaa', 'vastattavaa', 'tuotto', 'kulu')),
    poistettu INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE tilikausi (
    id INTEGER PRIMARY KEY,
    alku TEXT NOT NULL UNIQUE,
    loppu TEXT NOT NULL,
    tila TEXT NOT NULL DEFAULT 'avoin' CHECK (tila IN ('avoin', 'lukittu')),
    lukittu_aika TEXT,
    CHECK (alku <= loppu)
);
CREATE TABLE kausi (
    kuukausi TEXT PRIMARY KEY,
    tila TEXT NOT NULL CHECK (tila IN ('tasmaytetty', 'lukittu')),
    muutettu TEXT NOT NULL
);
CREATE TABLE tosite (
    id INTEGER PRIMARY KEY,
    tilikausi_id INTEGER NOT NULL REFERENCES tilikausi(id),
    numero INTEGER NOT NULL,
    laji TEXT NOT NULL,
    pvm TEXT NOT NULL,
    selite TEXT NOT NULL,
    avain TEXT UNIQUE,
    liite TEXT,
    liite_sha256 TEXT,
    lahde TEXT,
    passeli_nro TEXT,
    oikaisee_id INTEGER REFERENCES tosite(id),
    kirjattu TEXT NOT NULL,
    edellinen_tarkiste TEXT NOT NULL,
    tarkiste TEXT NOT NULL UNIQUE,
    UNIQUE (tilikausi_id, numero)
);
CREATE TABLE vienti (
    id INTEGER PRIMARY KEY,
    tosite_id INTEGER NOT NULL REFERENCES tosite(id),
    rivi INTEGER NOT NULL,
    tili TEXT NOT NULL REFERENCES tili(numero),
    debet INTEGER NOT NULL DEFAULT 0 CHECK (debet >= 0),
    kredit INTEGER NOT NULL DEFAULT 0 CHECK (kredit >= 0),
    selite TEXT,
    CHECK ((debet = 0) <> (kredit = 0)),
    UNIQUE (tosite_id, rivi)
);
CREATE TABLE erittely (
    id INTEGER PRIMARY KEY,
    tilikausi_id INTEGER NOT NULL REFERENCES tilikausi(id),
    tili TEXT NOT NULL REFERENCES tili(numero),
    era TEXT NOT NULL,
    summa INTEGER NOT NULL,
    tosite_id INTEGER REFERENCES tosite(id),
    huom TEXT
);
CREATE INDEX vienti_tili ON vienti(tili);
CREATE INDEX tosite_pvm ON tosite(pvm);

CREATE TRIGGER tosite_ei_muuteta BEFORE UPDATE ON tosite
BEGIN SELECT RAISE(ABORT, 'tositetta ei voi muuttaa; tee oikaisutosite'); END;
CREATE TRIGGER tosite_ei_poisteta BEFORE DELETE ON tosite
BEGIN SELECT RAISE(ABORT, 'tositetta ei voi poistaa; tee oikaisutosite'); END;
CREATE TRIGGER vienti_ei_muuteta BEFORE UPDATE ON vienti
BEGIN SELECT RAISE(ABORT, 'vientiä ei voi muuttaa; tee oikaisutosite'); END;
CREATE TRIGGER vienti_ei_poisteta BEFORE DELETE ON vienti
BEGIN SELECT RAISE(ABORT, 'vientiä ei voi poistaa; tee oikaisutosite'); END;
CREATE TRIGGER tosite_lukittuun_kauteen BEFORE INSERT ON tosite
WHEN EXISTS (SELECT 1 FROM kausi WHERE kuukausi = substr(NEW.pvm, 1, 7) AND tila = 'lukittu')
     OR (SELECT tila FROM tilikausi WHERE id = NEW.tilikausi_id) = 'lukittu'
BEGIN SELECT RAISE(ABORT, 'kausi on lukittu'); END;
CREATE TRIGGER tilikausi_ei_avata BEFORE UPDATE ON tilikausi
WHEN OLD.tila = 'lukittu'
BEGIN SELECT RAISE(ABORT, 'lukittua tilikautta ei voi muuttaa'); END;
CREATE TRIGGER kausi_ei_avata BEFORE UPDATE ON kausi
WHEN OLD.tila = 'lukittu'
BEGIN SELECT RAISE(ABORT, 'lukittua kuukautta ei voi avata'); END;
CREATE TRIGGER kausi_ei_poisteta BEFORE DELETE ON kausi
WHEN OLD.tila = 'lukittu'
BEGIN SELECT RAISE(ABORT, 'lukittua kuukautta ei voi avata'); END;
"""


class YhtioVirhe(Exception):
    """Tietokanta kuuluu eri yhtiölle kuin pyydettiin."""


def luo(polku, nimi, ytunnus):
    """Luo uuden tietokannan. Ei korvaa olemassa olevaa."""
    db = sqlite3.connect(polku)
    try:
        if db.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'yhtio'").fetchone()[0]:
            raise FileExistsError('tietokanta on jo olemassa: %s' % polku)
        db.executescript(SKEEMA)
        db.execute('INSERT INTO yhtio (id, nimi, ytunnus, skeemaversio) VALUES (1, ?, ?, ?)',
                   (nimi, ytunnus, VERSIO))
        db.commit()
    finally:
        db.close()
    return avaa(polku, ytunnus)


def avaa(polku, ytunnus):
    """Avaa yhtiön tietokannan ja varmistaa, että y-tunnus täsmää."""
    db = sqlite3.connect('file:%s?mode=rw' % polku, uri=True)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    rivi = db.execute('SELECT nimi, ytunnus, skeemaversio FROM yhtio WHERE id = 1').fetchone()
    if rivi is None or rivi['ytunnus'] != ytunnus:
        db.close()
        raise YhtioVirhe('tietokanta %s ei ole yhtiön %s' % (polku, ytunnus))
    if rivi['skeemaversio'] != VERSIO:
        db.close()
        raise RuntimeError('tietokannan versio %s, ohjelma tukee versiota %s' % (rivi['skeemaversio'], VERSIO))
    return db
