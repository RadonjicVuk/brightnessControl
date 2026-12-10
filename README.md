# Brightness Control

Menja osvetljenje ekrana laptopa (Windows) pokretom ruke preko kamere i MediaPipe-a.

- Palac i kažiprst **spojeni** → 0%
- Palac i kažiprst **potpuno razdvojeni** → 100%
- Između ide postepeno. Rastojanje se deli sa veličinom šake, pa ne zavisi od udaljenosti od kamere.
- Ostali prsti (srednji, domali, mali) treba da budu bar malo ispruženi dok podešavaš.

## Pauza

- Stisni **pesnicu** i drži oko 1 sekunde → pauza (krug na vrhu pokazuje napredak). Ponovi za nastavak.
- Ili pritisni **P**.
- **Q** ili **Esc** zatvara program.

## Pokretanje

```powershell
cd C:\Users\zika\OneDrive\Desktop\brightnessControl
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Pri prvom pokretanju program skida MediaPipe model (`models/hand_landmarker.task`, ~8 MB).

## Podešavanje

Sve je u `config.py`:
- `RATIO_CLOSED` / `RATIO_OPEN`: koliki razmak znači 0% i 100%. Vrednost „Odnos prstiju" se vidi dole na ekranu, pa po njoj podesi.
- `SMOOTHING`: manje = glatkije, više = brže reaguje.
- `CAMERA_INDEX`: ako imaš više kamera.

## Fajlovi

- `main.py` – glavna petlja, prikaz, pauza
- `hand_tracker.py` – MediaPipe praćenje šake i detekcija gestova
- `brightness.py` – menjanje osvetljenja u pozadinskoj niti
- `config.py` – podešavanja
