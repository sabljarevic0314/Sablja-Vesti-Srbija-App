<p align="center"><img src="assets/icon.png" width="128" alt="Sablja Vesti Srbija"></p>

# Sablja Vesti Srbija

**Vesti iz 43 srpska medija u jednoj aplikaciji, za Windows i Android.** Bez naloga, bez reklama u aplikaciji i bez praćenja.
Ista vest iz više medija stoji na jednom mestu, pa odmah vidite kako ko piše.

*A Windows and Android reader for Serbian news: 43 outlets in one place, with the same story grouped across them.
The interface is in Serbian (Latin script).*

## Preuzimanje

### Windows

1. Otvorite [najnovije izdanje](../../releases/latest).
2. Pod **Assets** preuzmite **`SabljaVestiSrbija-Setup.exe`** i pokrenite ga.
3. Ako Windows prikaže *"Windows protected your PC"* (aplikacija nije digitalno potpisana), kliknite
   **More info → Run anyway**.

Potreban je 64-bitni Windows. Administratorska prava nisu potrebna. Nova verzija se instalira preko stare.

### Android

1. Otvorite [najnovije izdanje](../../releases/latest) na telefonu.
2. Pod **Assets** preuzmite **`SabljaVestiSrbija-1.1.0.apk`** i otvorite ga.
3. Android će tražiti dozvolu za instaliranje iz pregledača: dozvolite, pa se vratite i potvrdite.

Potreban je Android 7 ili noviji, na 64-bitnom (ARM) telefonu.

## Šta aplikacija radi

- **Glavno**: vesti o kojima piše najviše medija, sa pregledom kako ih ko prenosi.
- **Najnovije**: sve redom kako stiže, po temama i po mediju.
- **Istraživanja**: CINS, BIRN, KRIK, Istinomer i Raskrikavanje.
- **Sačuvano**: sačuvani članci i njihove slike ostaju trajno i mogu se čitati i bez interneta.
- **Pretraga**: svi članci iz poslednja 2 ili 3 dana, ćirilicom ili latinicom, sa kvačicama ili bez njih.
- **Mediji**: uključite ili isključite svaki medij (ili sve odjednom) i dodajte bilo koji drugi RSS.

Članak se otvara pored liste kao čist tekst, sa slikama na svom mestu. Video-snimci i objave sa društvenih
mreža prikazuju se kao kartice koje se otvaraju u pregledaču. Kada sajt daje samo kratak opis, dugme
**Otvori sajt** vodi na ceo članak.

Uz to: ćirilica se po želji prikazuje kao latinica, promotivni članci se mogu sakriti, a tema može biti crna ili bela.

Na telefonu su odeljci na dnu ekrana, članak se otvara preko celog ekrana, a lista se osvežava povlačenjem nadole.

### Prečice (Windows)

| Taster | Radnja |
| --- | --- |
| **F5** | osveži |
| **Ctrl+F** | pretraga |
| **← →** | prethodni / sledeći članak |
| **Esc** | zatvori članak |
| **F11** | ceo ekran |

## Mediji

| Grupa | Mediji |
| --- | --- |
| **Nezavisni i kritički** | N1, Insajder, BIRN, CINS, Danas, Nova, KRIK, Vreme, Radar, Nedeljnik, Beta, 021, Južne vesti, Slobodna Evropa, BBC na srpskom, DW, Istinomer, Raskrikavanje, Mašina, Peščanik, Zoomer* |
| **Biznis, tehnologija i sport** | Forbes Srbija, Nova ekonomija, Sport Klub, PC Press, Benchmark, Biznis.rs*, BIF*, Mozzart Sport* |
| **Ostali mediji** | RTS*, Politika*, NIN*, Euronews Srbija*, Tanjug*, Blic*, B92*, Telegraf*, Mondo*, Kurir*, Večernje novosti*, Republika*, Informer*, Alo* |

Pri prvom pokretanju birate koje medije želite da pratite. \* Nisu unapred označeni. Izbor kasnije menjate na strani **Mediji**.

## Podaci i privatnost

Članci i podešavanja čuvaju se samo na vašem uređaju: na Windowsu u `%LOCALAPPDATA%\Sablja Vesti Srbija`, gde
ostaju i posle deinstalacije, a na Androidu u samoj aplikaciji, pa se brišu zajedno sa njom. Članci i slike se brišu posle 3 dana, ili posle 2 ako tako izaberete u podešavanjima;
sačuvani članci i njihove slike ostaju trajno. Aplikacija preuzima vesti, slike i podatke o snimcima direktno sa sajtova medija i servisa
koje oni koriste, pa oni vide vašu IP adresu kao i pri običnoj poseti.
Jednom dnevno aplikacija pita GitHub da li postoji nova verzija, što možete isključiti u podešavanjima.

Aplikacija nije povezana ni sa jednim medijem. Svi tekstovi, slike i snimci pripadaju svojim vlasnicima.

## Run from source

The Windows app is Python 3.14 (below). The Android app is Flutter: see [phone/README.md](phone/README.md).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Tests: `.venv\Scripts\python -m pip install pytest`, then `.venv\Scripts\python -m pytest -q tests`.

## Build

Needs [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
.venv\Scripts\python -m pip install pyinstaller flet-cli==1.1.2
.\build.ps1        # -> dist\SabljaVestiSrbija.exe and dist\SabljaVestiSrbija-Setup.exe
.\phone\build.ps1  # -> dist\SabljaVestiSrbija-1.1.0.apk (needs Flutter and the Android SDK)
```

## Licence

Free for personal, non-commercial use. See [LICENSE](LICENSE).
