# kirjanpito-ohjelma

Pienen sijoitusyhtiön kirjanpito-ohjelma: yksi SQLite-tietokanta per yhtiö, Python 3.9+, vain vakiokirjasto.

Repossa on **vain koodi ja testit keksityillä luvuilla**. Yhtiöiden kirjanpitotiedot, tiliöintisäännöt ja
tositteet ovat yhtiöiden omissa iCloud-kansioissa, eivätkä ne kuulu tänne.

## Periaatteet

- Rahasummat senttiä, kokonaislukuina.
- Tositteen debet = kredit, tai sitä ei kirjata.
- Tositteet ja viennit ovat vain lisättäviä; korjaus tehdään oikaisutositteella (`kp.oikaise`).
- Jokaisella tositteella on SHA-256-tarkiste, joka sisältää edellisen tositteen tarkisteen. `kp.tarkista` löytää
  jälkikäteiset muutokset ja poistot.
- Lukittuun kuukauteen tai tilikauteen ei voi kirjata, eikä lukitusta voi purkaa.
- Tositenumerointi juoksee tilikausittain ilman aukkoja. Sama `avain` kirjataan vain kerran.
- Tietokanta avataan aina y-tunnuksella (`kp.avaa(polku, ytunnus)`), jotta yhtiöt eivät sekoitu.

## Testit

    python3 -m unittest discover -s testit -t .
