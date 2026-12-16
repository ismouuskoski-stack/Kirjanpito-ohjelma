# Ohjeet Claudelle

- Vastaa ja kommentoi suomeksi.
- Älä lisää repoon yhtiöiden oikeita tietoja (tilikartat, tiliöintisäännöt, viennit, tositteet, nimet, IBANit). Testit tehdään keksityillä luvuilla.
- Yhtiöraja: ohjelma käsittelee kerrallaan yhtä yhtiötä; tietokanta avataan y-tunnuksella.
- Vain Pythonin vakiokirjasto ytimessä. Raporttien PDF/A-tiedostoihin saa käyttää ReportLabia (Ismo hyväksyi 16.12.2026); muita ulkopuolisia kirjastoja ei ilman hyväksyntää. Tue Python 3.9+.
- Älä heikennä muuttumattomuutta (liipaisimet, tarkisteketju, lukitus) testin läpäisemiseksi.
- Aja testit: `python3 -m unittest discover -s testit -t .`
