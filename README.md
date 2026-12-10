# StockLite – CI/CD pipeline példa alkalmazással

## 1. Áttekintés

A projekt egy teljes (end-to-end) CI/CD folyamatot valósít meg egy egyszerű üzleti alkalmazáson. Minden `main` ágra történő `git push` automatikusan elindítja a pipeline-t, amely:

1. **ellenőrzi és teszteli** a kódot (lint + 12 automata teszt),
2. **buildeli** a telepíthető artifactot (Docker image) és feltölti a registrybe,
3. **telepíti** a sandbox környezetbe,
4. **füstteszttel igazolja**, hogy az új verzió elindult és az üzleti funkciók elérhetők.

| Elem | Választott eszköz |
|---|---|
| Verziókezelés | Git + GitHub |
| CI/CD eszköz | GitHub Actions |
| Alkalmazás | Python 3.12, Flask, SQLite, Gunicorn |
| Tesztelés | pytest, ruff (lint) |
| Artifact | Docker image (GitHub Container Registry, `ghcr.io`) |
| Sandbox / célkörnyezet | Linux VM (vagy WSL2) Dockerrel + GitHub self-hosted runner |
| Telepítés | Docker Compose |

## 2. Az alkalmazás (üzleti funkciók)

A StockLite egy mini raktárkészlet-kezelő:

- termékek felvétele (cikkszám, megnevezés, készlet, minimális készlet),
- készletmozgás: bevételezés (+) és kiadás (−), negatív készlet nem engedélyezett,
- alacsony készlet jelzése (készlet < minimum), szűrés ezekre,
- termék törlése,
- webes felület a böngészőből (`/`), REST API (`/api/...`).

### REST API

| Metódus | Végpont | Leírás |
|---|---|---|
| GET | `/health` | Állapot + futó verzió (commit SHA) |
| GET | `/api/products[?low_stock=true]` | Terméklista |
| POST | `/api/products` | Új termék (`sku`, `name`, `quantity`, `min_quantity`) |
| GET | `/api/products/{id}` | Egy termék |
| POST | `/api/products/{id}/movements` | Készletmozgás (`{"delta": 5}` vagy `{"delta": -3}`) |
| DELETE | `/api/products/{id}` | Törlés |

Hibakódok: `400` érvénytelen adat, `404` nem létező termék, `409` duplikált cikkszám vagy elégtelen készlet.

## 3. Repository szerkezet

```
stocklite/
├── .github/workflows/ci-cd.yml   # pipeline definíció
├── app/
│   ├── __init__.py               # alkalmazás + API
│   └── templates/index.html      # webes felület
├── tests/test_api.py             # automata tesztek
├── deploy/
│   ├── docker-compose.yml        # telepítési leíró
│   └── smoke_test.sh             # telepítés utáni füstteszt
├── Dockerfile                    # artifact leírója (multi-stage)
├── wsgi.py                       # Gunicorn belépési pont
├── requirements.txt / requirements-dev.txt
└── pyproject.toml                # pytest + ruff konfiguráció
```

## 4. A pipeline felépítése

```
git push (main)
     │
     ▼
┌────────────┐    ┌────────────────────┐    ┌──────────────────────────┐
│ 1. test    │ ─► │ 2. build           │ ─► │ 3. deploy (self-hosted)  │
│ ruff       │    │ docker build       │    │ docker compose pull/up   │
│ pytest     │    │ push → ghcr.io     │    │ smoke_test.sh            │
│ (GH runner)│    │ tag: <sha>, latest │    │ (sandbox VM)             │
└────────────┘    └────────────────────┘    └──────────────────────────┘
```

**Triggerek:** push a `main` ágra (teljes pipeline), pull request (csak a `test` job fut – a hibás kód nem jut a `main`-be), illetve kézi indítás (`workflow_dispatch`).

**1. `test` job** – GitHub által hosztolt Ubuntu runneren telepíti a függőségeket, lefuttatja a `ruff` lintert és a pytest teszteket. A JUnit eredményfájlt pipeline artifactként feltölti. Hibás teszt esetén a pipeline itt megáll.

**2. `build` job** – Multi-stage Dockerfile alapján elkészíti az image-et, amelybe beégeti a verziót (rövid commit SHA). Két tagot kap: `<sha>` (visszakövethető, rollbackhez) és `latest`. Feltöltés a GitHub Container Registrybe a beépített `GITHUB_TOKEN`-nel – külön titok nem kell.

**3. `deploy` job** – A sandbox gépen futó self-hosted runneren fut. Letölti a pontosan ehhez a commithoz tartozó image-et, Docker Compose-zal lecseréli a futó konténert (az adatok egy named volume-ban megmaradnak), majd lefuttatja a füsttesztet. A `concurrency` beállítás biztosítja, hogy egyszerre csak egy telepítés fusson.

### Definition of Done igazolása

A `deploy/smoke_test.sh` a telepített példányon ellenőrzi, hogy:

1. a `/health` válaszol, és **pontosan az új commit verziója** fut,
2. létre lehet hozni egy terméket (üzleti funkció),
3. a készletmozgás helyesen módosítja a készletet,
4. a törlés működik,
5. a webes felület betölt.

Ha bármelyik lépés hibázik, a pipeline piros, és a konténer naplója megjelenik a job kimenetében.

## 5. Beállítás lépésről lépésre

### 5.1 Repository
```bash
git init
git add .
git commit -m "StockLite: alkalmazás és CI/CD pipeline"
git branch -M main
git remote add origin https://github.com/<felhasznalo>/stocklite.git
git push -u origin main
```

### 5.2 Sandbox környezet (célgép)
Egy Ubuntu VM (VirtualBox, Hyper-V, felhő VM) vagy WSL2, amin fut a Docker:
```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # utána ki- és bejelentkezés
```

### 5.3 Self-hosted runner regisztrálása
GitHub repository → **Settings → Actions → Runners → New self-hosted runner → Linux**. Az ott megadott parancsokat a sandbox gépen kell futtatni (letöltés, `./config.sh --url ... --token ...`), majd szolgáltatásként indítani:
```bash
sudo ./svc.sh install
sudo ./svc.sh start
```
A runner ezután „Idle” státusszal megjelenik a GitHubon.

### 5.4 Első futtatás
Bármely push a `main` ágra elindítja a pipeline-t (**Actions** fül). Siker után az alkalmazás a sandbox gépen elérhető: **http://localhost:8080** (vagy `http://<vm-ip>:8080`).

### Alternatíva self-hosted runner nélkül
A repository **Settings → Secrets and variables → Actions → Variables** alatt a `DEPLOY_RUNNER` változót `ubuntu-latest`-re állítva a deploy job egy GitHub által hosztolt, ideiglenes VM-en fut. A telepítés és a füstteszt ugyanúgy lefut, de a gép a job végén megszűnik, így az alkalmazás utána nem érhető el – bemutatáshoz a self-hosted változat ajánlott.

## 6. Lokális fejlesztés

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
pytest -v
flask --app wsgi run            # http://localhost:5000
```

Konténerben:
```bash
docker build -t stocklite:local --build-arg APP_VERSION=local .
docker run --rm -p 8080:8000 stocklite:local
bash deploy/smoke_test.sh http://localhost:8080 local
```

## 7. Rollback

Minden image a commit SHA-jával is taggelve van, így egy korábbi verzió visszaállítása:
```bash
cd deploy
IMAGE=ghcr.io/<felhasznalo>/stocklite IMAGE_TAG=<korabbi_sha> docker compose -p stocklite up -d
```
Vagy a hibás commit `git revert`-je és push – a pipeline automatikusan telepíti a javított állapotot.

## 8. Biztonsági és üzemeltetési megfontolások

- A konténer nem root felhasználóként fut (`appuser`, UID 10001).
- Multi-stage build: a futtatási image-ben nincs build eszköz, kisebb a támadási felület.
- Docker `HEALTHCHECK` a konténer állapotának figyelésére, `restart: unless-stopped` automatikus újraindításhoz.
- A registry hozzáférés a rövid életű `GITHUB_TOKEN`-nel történik, minimális jogosultságokkal (`packages: write` csak a build jobban).
- Az adatbázis named volume-ban van, így telepítéskor nem vész el.
