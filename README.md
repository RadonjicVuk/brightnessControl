# Kontrola osvetljenja

Menjaj osvetljenje ekrana laptopa pokretom ruke ispred kamere.

## Pokretanje

Dva puta klikni na **`Pokreni.bat`**.

Prvi put program sam instalira šta mu treba (par minuta, potreban internet). Posle se otvara odmah.

## Kako se koristi

1. Podigni ruku ispred kamere, prsti okrenuti ka kameri.
2. Raširi palac i kažiprst za svetlije, spoji ih za tamnije.
3. Drži prste mirno pola sekunde i osvetljenje se zaključa.
4. Spusti ruku. Kad poželiš promenu, samo pomeri prste.

Na ekranu uvek piše šta treba da uradiš, a gore desno je stanje: **Aktivno**, **Zaključano**, **Otključavam…** ili **Pauza**.

| Taster | Šta radi |
|---|---|
| P | pauza / nastavak |
| H | prikaži / sakrij uputstvo |
| D | tehnički detalji (FPS, vrednosti) |
| Q ili Esc | izlaz |

## Ako nešto ne radi

- **Kamera nije dostupna:** zatvori Zoom, Teams i slične programe, i proveri Podešavanja > Privatnost > Kamera.
- **Osvetljenje se ne menja:** program radi sa ekranom laptopa; spoljni monitori to često ne dozvoljavaju.
- **Neočekivana greška:** detalji su u fajlu `greska.log` u ovom folderu.

## Kako radi (za napredne)

- Gledaju se samo palac i kažiprst. Rastojanje se deli sa veličinom šake, pa ne zavisi od udaljenosti.
- Kontrola radi samo kad su vrhovi palca i kažiprsta upereni ka kameri (`FINGER_POINTING_MIN`).
- Protiv lažnih detekcija (npr. uvo): viši prag pouzdanosti, provera leva/desna šaka, minimalna veličina, i šaka mora da prođe provere nekoliko frejmova zaredom (`STABLE_FRAMES`).
- Zaključavanje: prsti mirni 0.5 s (dozvoljeno sitno drhtanje, `STILL_TOLERANCE`) → zaključano. Kad je zaključano, prvi pokret pokreće buffer od 0.3 s bez promena. Ako ruka nestane ili se prsti vrate, ostaje zaključano; ako su i posle buffera pomereni, otključava se. Računaju se i mali i spori pokreti (`UNLOCK_TOLERANCE`).

Sva podešavanja su u `config.py` (`RATIO_CLOSED`/`RATIO_OPEN`, `SMOOTHING`, `LOCK_HOLD_SECONDS`, `LOCK_BUFFER_SECONDS`, `STILL_TOLERANCE`, `UNLOCK_TOLERANCE`, `CAMERA_INDEX`...). Vrednosti za podešavanje vidiš pritiskom na **D**.

Ručno pokretanje iz terminala:

```powershell
.\.venv\Scripts\python.exe main.py
```

## Fajlovi

- `Pokreni.bat` – pokretanje duplim klikom (prvi put i instalacija)
- `main.py` – glavna petlja i poruke
- `ui.py` – izgled prozora
- `hand_tracker.py` – MediaPipe praćenje šake
- `lock_logic.py` – stanja Aktivno / Otključavam / Zaključano
- `brightness.py` – menjanje osvetljenja u pozadinskoj niti
- `config.py` – podešavanja
