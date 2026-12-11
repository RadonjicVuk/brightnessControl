# Brightness Control

Menja osvetljenje ekrana laptopa (Windows) pokretom ruke preko kamere i MediaPipe-a.

- Palac i kažiprst **spojeni** → 0%
- Palac i kažiprst **potpuno razdvojeni** → 100%
- Između ide postepeno. Rastojanje se deli sa veličinom šake, pa ne zavisi od udaljenosti od kamere.
- Gledaju se samo palac i kažiprst; ostali prsti mogu biti kako god.
- Kontrola radi samo kad su **vrhovi palca i kažiprsta upereni ka kameri** (`FINGER_POINTING_MIN`). Prsti upereni gore ili u stranu se ignorišu.
- Protiv lažnih detekcija (npr. uvo): viši prag pouzdanosti, provera leva/desna šaka, minimalna veličina i šaka mora da prođe provere nekoliko frejmova zaredom (`STABLE_FRAMES`).

## Zaključavanje

- Kad palac i kažiprst **miruju 0.5 s**, osvetljenje se **ZAKLJUČAVA** (traka gore desno pokazuje napredak).
- Zatim ide **BUFFER 1 s**: ništa ne menja osvetljenje, da stigneš da spustiš ruku.
- Ruka van kadra → ostaje zaključano.
- Ako posle buffera pomeriš prste (ruka i dalje u kadru, ili se ponovo pojavi), kontrola se otključava → **AKTIVNO**.
- **P** = ručna pauza, **Q** ili **Esc** zatvara program.
- Vremena i tolerancije su u `config.py` (`LOCK_HOLD_SECONDS`, `LOCK_BUFFER_SECONDS`, `STILL_TOLERANCE`, `UNLOCK_TOLERANCE`).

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

- `main.py` – glavna petlja i prikaz
- `hand_tracker.py` – MediaPipe praćenje šake
- `lock_logic.py` – stanja AKTIVNO / BUFFER / ZAKLJUČANO
- `brightness.py` – menjanje osvetljenja u pozadinskoj niti
- `config.py` – podešavanja
