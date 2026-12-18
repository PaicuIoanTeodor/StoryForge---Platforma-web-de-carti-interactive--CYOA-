# StoryForge – platformă web de cărți interactive (CYOA)

Aplicație web în care cititorii parcurg **povești cu alegeri** („Choose Your Own Adventure”): la finalul fiecărui capitol aleg încotro merge povestea.
Modelul comercial este *freemium*: unele capitole sunt gratuite, altele se deblochează cu **tokenuri** sau prin **abonament**. Autorii își publică propriile povești,
iar administratorii moderează conținutul și utilizatorii.

Proiect pentru disciplina **Paradigme de proiectare a aplicațiilor web (PPAW)**: Django 6 + PostgreSQL, cu API REST, interfețe Vue 3, nivel de servicii,
injectare de dependențe proprie, cache, jurnalizare și mesagerie (RabbitMQ).

## Cuprins
1. [Funcționalități](#funcționalități)
2. [Arhitectura](#arhitectura)
3. [Ce face fiecare componentă](#ce-face-fiecare-componentă)
4. [Instalare și rulare](#instalare-și-rulare)
5. [Conturi de test și date de acces](#conturi-de-test-și-date-de-acces)
6. [Variabile de mediu](#variabile-de-mediu)
7. [Mesagerie cu RabbitMQ (opțional)](#mesagerie-cu-rabbitmq-opțional)
8. [API – exemple](#api--exemple)
9. [Teste](#teste)
10. [Structura proiectului](#structura-proiectului)

## Funcționalități

| Rol | Ce poate face |
|---|---|
| **Cititor** | caută și citește povești, face alegeri între capitole, deblochează capitole cu tokenuri, ține favorite și „continuă lectura”, scrie recenzii, raportează conținut, cumpără abonamente și pachete de tokenuri, scrie pe forum |
| **Autor** | își creează, editează și șterge propriile povești și capitole (cu alegerile dintre ele), vede statistici |
| **Administrator** | CRUD pe utilizatori, povești, capitole și planuri; blochează conturi (cu motiv obligatoriu, vizibil utilizatorului) și povești; rezolvă raportări; vede plăți, jurnal de audit, starea cache-ului și a cozilor de mesaje |

Ștergerea este **logică** acolo unde datele trebuie păstrate (utilizatori, povești, planuri, forum, capitole cu istoric, plăți) și **fizică** doar pentru date fără valoare de arhivă (favorite, recenzii).

## Arhitectura

```mermaid
flowchart TD
    subgraph Prezentare["Nivel de prezentare (web_mvc)"]
        SPA["Aplicația Vue 3<br/>(spa.js, plans_admin.js)"]
        MVC["Panou admin MVC<br/>(admin_area)"]
        API["Controllere API<br/>(web_mvc/api)"]
    end
    MW["Middleware: scope DI per cerere,<br/>erori globale, CORS, rol admin"]
    subgraph Servicii["Nivel de business (servicii)"]
        SVC["Servicii: User, Auth, Story, Subscription,<br/>Reading, Engagement, TokenPack, Forum,<br/>Moderation, Admin"]
        DI["Container DI"]
        CACHE["Cache"]
        EV["Evenimente + comenzi"]
    end
    ACC["Accesori la date (nivel_acces_date) – ORM"]
    DB[("PostgreSQL")]
    MQ[["RabbitMQ"]]
    W["Worker"]

    SPA -->|HTTP + token| API
    MVC --> MW
    API --> MW --> SVC
    SVC --> ACC --> DB
    SVC --> CACHE
    SVC --> EV
    EV -->|comandă| MQ --> W
    EV -->|eveniment fanout| MQ
    DI -.injectează.-> SVC
```

Regula de bază: **controllerele nu ating baza de date**. Ele cer unui serviciu o operație; serviciul aplică regulile de business și apelează accesorii; accesorii sunt singurele
care vorbesc cu ORM-ul. Dependențele se primesc prin constructor (injectare de dependențe), nu se creează în interiorul claselor.

## Ce face fiecare componentă

### 1. Modelele (`librarie_modele/`)
Entitățile aplicației, definite *Code First* (tabelele se generează din clase, prin migrări).

| Entitate | Rol |
|---|---|
| `Users` | cont de utilizator: nume, e-mail, parolă (hash), rol (`user` / `admin`), stare (activ / blocat, cu motiv), ștergere logică |
| `Stories` | o poveste: autor (cheie străină), titlu, sinopsis, vârstă recomandată, stare (ciornă / publicată), blocare cu motiv, ștergere logică |
| `Chapters` | un capitol al unei povești: număr, text, cost în tokenuri |
| `Choices` | o alegere de la finalul unui capitol, care duce la alt capitol sau la final |
| `SubscriptionPlans` | planurile de abonament (preț, interval, tokenuri pe perioadă, citire nelimitată), cu dezactivare logică |
| `Subscriptions` | abonamentul unui utilizator la un plan, cu perioada de valabilitate |
| `Payments` | fiecare încercare de plată (reușită sau eșuată, cu motivul), păstrată ca dovadă |
| `TokenWallets`, `TokenTransactions` | soldul de tokenuri al utilizatorului și istoricul tuturor mișcărilor |
| `TokenPacks` | pachete de tokenuri de cumpărat |
| `ChapterUnlocks` | ce capitole a deblocat deja un utilizator (nu plătește de două ori) |
| `Reviews`, `Favorites`, `ReadingProgress` | recenzii (nota 1–5), povești favorite, locul unde a rămas cititorul |
| `Reports` | raportări de conținut, cu stare și rezoluție |
| `ForumThreads`, `ForumPosts` | subiecte și mesaje de forum |
| `Notifications`, `AuditLogs` | notificările utilizatorului și jurnalul de audit al operațiilor importante |

### 2. Accesul la date (`nivel_acces_date/`)
Câte un *accesor* pentru fiecare grup de entități (`UserAccessor`, `StoryAccessor`, `ChapterAccessor`, `SubscriptionPlanAccessor`, `WalletAccessor`, …).
Un accesor conține doar interogări și salvări prin ORM (`get_by_id`, `add_entity`, `update_entity`, `soft_delete`, …), fără reguli de business.
Sunt singletoni în container, fiindcă nu păstrează stare.

### 3. Nivelul de servicii (`servicii/`) – inima aplicației
Aici stă logica de business. Fiecare serviciu implementează o interfață din `interfaces.py`, iar controllerele depind doar de interfețe.

| Serviciu | Ce face |
|---|---|
| `UserService` | creare / modificare / ștergere logică a conturilor, blocare cu motiv obligatoriu, profilul utilizatorului |
| `AuthService` | verifică parola și emite un **token de acces semnat**, valabil 8 ore |
| `StoryService` | catalogul de povești (cu cache), povestea și capitolele ei, administrarea poveștilor, blocare / ștergere, poveștile proprii ale autorului |
| `SubscriptionService` | planurile (cu cache), cumpărarea unui abonament: încasare, înregistrarea plății, activare, tokenuri; upgrade, downgrade, anulare |
| `TokenPackService` | cumpărarea pachetelor de tokenuri |
| `ReadingService` | deschiderea unui capitol: verifică dreptul de acces, scade tokenurile și deblochează capitolul, memorează progresul |
| `EngagementService` | recenzii, favorite, „continuă lectura”, raportări |
| `ModerationService` | rezolvarea raportărilor (de exemplu blocarea poveștii raportate) |
| `ForumService` | subiecte și mesaje, cu regulile de editare / ștergere |
| `AdminService` | cifrele tabloului de bord, plățile și jurnalul de audit pentru panoul de administrare |

Componente de sprijin din același pachet:

| Fișier | Rol |
|---|---|
| `di.py`, `container_configurer.py` | **containerul de injectare a dependențelor**: construiește automat clasele după tipurile din constructor; durate de viață *singleton* / *scoped* (o instanță per cerere HTTP) / *transient*; detectează dependențe circulare și „captive dependencies”. `container_configurer.py` este locul unde se înregistrează totul |
| `cache.py` | `MemoryCacheService`: cache în memorie cu expirare implicită de 60 de minute, ștergere pe model de chei (`^plans:`), contoare hit / miss |
| `log.py` | jurnalizare pe clase (decoratorul `@logged`), nivel `TRACE`, fișiere cu arhivare zilnică |
| `events.py`, `consumers.py` | magistrala de evenimente de business, cu trei consumatori independenți: **audit**, **notificări**, **jurnal** |
| `exceptions.py` | erori de business (`NotFoundError`, `BusinessValidationError`, `PaymentError`, `AccountBannedError`, …) transformate global în răspunsuri HTTP |
| `dto.py`, `mapper.py` | obiectele de transfer către API și maparea automată model → DTO |
| `payment_gateway.py` | procesator de plăți simulat (carduri de test) |

#### Mesageria (`servicii/messaging/`)

| Fișier | Rol |
|---|---|
| `events.py` | evenimente tipizate, la timpul trecut: `PlanUpdated`, `StoryCatalogChanged` |
| `pubsub.py` | `IConsumer`, `EventPublisher`, `ConsumerService`: publică un eveniment către toți consumatorii, în ordinea priorității; eroarea unuia nu îi oprește pe ceilalți |
| `consumers.py` | consumatori cu o singură responsabilitate: invalidare cache, audit, jurnal, `Forwarder` către broker |
| `commands.py`, `command_sender.py` | comanda `SendPurchaseReceipt` (trimite chitanța după o plată) și trimiterea ei în coadă |
| `worker.py` | procesarea comenzii într-un Worker separat (scrie chitanța în `outbox/`) |
| `broker.py`, `rabbitmq.py` | brokerul în memorie (implicit, fără Docker) și brokerul RabbitMQ real, cu același contract |
| `subscriber.py` | abonarea fiecărei instanțe la exchange-ul fanout, ca să-și invalideze cache-ul când altă instanță modifică datele |
| `topology.py`, `factory.py` | numele cozilor / exchange-urilor și alegerea brokerului după variabila `BROKER` |

### 4. Nivelul de prezentare (`web_mvc/`)

| Componentă | Rol |
|---|---|
| `api/` | **controllere API pe resurse**: `auth`, `shop` (planuri, abonamente, pachete), `account`, `reader`, `author`, `forum`, `admin`, `demo`. `base.py` conține filtrele de acțiune `@authenticated`, `@admin_only`, `@own_data` (echivalentul lui `[Authorize]`) |
| `admin_area/` | **panoul de administrare MVC**: tablou de bord, utilizatori, povești, capitole, raportări, plăți, audit |
| `controllers.py`, `story_controllers.py`, `viewmodels.py` | paginile MVC cu ViewModel-uri și validări în română |
| `errors.py` | tratarea globală a erorilor: erorile de business devin JSON pe `/api/` sau pagina 404; o eroare neprevăzută devine 500 și se jurnalizează o singură dată |
| `di_middleware.py`, `di_routing.py` | creează un scope de injectare la fiecare cerere și leagă rutele de controllere |
| `middleware.py`, `cors.py` | acces rezervat administratorilor pe `/admin-panel/`; CORS pentru API pe altă gazdă |
| `urls.py` | toate rutele, grupate pe controllere |
| `static/web_mvc/` | **interfețele Vue 3** (fără pas de build): `spa.js` (aplicația utilizatorului), `plans_admin.js` (CRUD planuri prin API), `sf-api.js` (client API cu token) |
| `templates/` | șabloanele HTML |
| `management/commands/` | `seed_demo` (date de test) și `run_worker` (Worker-ul RabbitMQ) |

### 5. Configurare (`config/`)
`settings.py` (baza de date, cache, jurnal, mesagerie), `urls.py` + `urls_mvc.py` + `urls_api.py` (aplicația poate rula întreagă sau separat: doar pagini / doar API, ca două gazde),
`wsgi.py` (punct de intrare pentru Waitress / IIS).

### Un exemplu de la cap la coadă: cumpărarea unui abonament
1. Vue trimite `POST /api/users/{id}/upgrade/{plan}` cu tokenul în antet.
2. `@authenticated` / `@own_data` verifică tokenul și că utilizatorul acționează pe contul lui.
3. `SubscriptionService.purchase` verifică contul, încasează prin gateway, salvează plata, abonamentul și tokenurile într-o singură tranzacție.
4. Serviciul publică `SubscriptionPurchased` (consumatorii scriu auditul, notificarea și linia de jurnal) și trimite comanda `SendPurchaseReceipt` în coadă.
5. Worker-ul trimite chitanța fără să întârzie răspunsul către client.

## Instalare și rulare

**Cerințe:** Python 3.12+ și PostgreSQL 14+ pornit. Docker este necesar doar pentru RabbitMQ (opțional).

```powershell
# 1. Clonează proiectul și intră în folder
git clone https://github.com/<cont>/StoryForge---Platforma-web-de-carti-interactive--CYOA-.git
cd StoryForge---Platforma-web-de-carti-interactive--CYOA-

# 2. Mediu virtual și dependențe
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Baza de date (ajustează calea către PostgreSQL și parola ta)
$env:PGPASSWORD = "parola_postgres"
$env:PGCLIENTENCODING = "UTF8"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -h localhost -U postgres -c "CREATE DATABASE storyforge_mvc;"

# 4. Tabelele și datele de test
python manage.py migrate
python manage.py seed_demo

# 5. Pornește aplicația
python manage.py runserver
```

Apoi deschide:

| Adresă | Ce vezi |
|---|---|
| http://127.0.0.1:8000/login/ | autentificare |
| http://127.0.0.1:8000/ | aplicația cititorului / autorului (Vue) |
| http://127.0.0.1:8000/admin-panel/ | panoul de administrare |
| http://127.0.0.1:8000/api/plans | API (planurile sunt publice) |

> Variabilele `PGPASSWORD` (și, la nevoie, `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`) trebuie setate în fiecare fereastră PowerShell în care rulezi `migrate`, `runserver` sau testele.

## Conturi de test și date de acces

`seed_demo` creează aceste conturi. **Parola tuturor este `parola123`.**

| Utilizator | Rol |
|---|---|
| `admin` | administrator |
| `mihai`, `ioana`, `elena`, `andrei` | utilizatori obișnuiți (mihai și ioana au și povești) |

* **PostgreSQL:** utilizatorul și parola sunt cele ale instalării tale (implicit utilizatorul `postgres`), date prin variabilele `PGUSER` / `PGPASSWORD`. **Nu pune parola în cod și nu o urca pe GitHub.**
* **Comutatorul de demonstrație** din bara de sus („autentifică-te ca…”) merge fără parolă și este activ doar cu `DEMO_MODE=1` (implicit). Oprește-l cu `DEMO_MODE=0`.
* **Carduri de test pentru plăți:** orice număr de 16 cifre este acceptat; terminat în `0002` = refuzat, terminat în `9995` = fonduri insuficiente.
* **RabbitMQ (dacă îl pornești):** `guest` / `guest`, interfața pe http://localhost:15672.

## Variabile de mediu

| Variabilă | Implicit | Rol |
|---|---|---|
| `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE` | `localhost`, `5432`, `postgres`, – , `storyforge_mvc` | conexiunea la PostgreSQL |
| `DEBUG` | `1` | în producție se setează `0` |
| `SECRET_KEY` | cheie de dezvoltare | **obligatorie** când `DEBUG=0` (semnează tokenurile) |
| `DEMO_MODE` | `1` | comutatorul de demonstrație |
| `APP_MODE` | `all` | `all` / `mvc` / `api` (pagini și API împreună sau separate) |
| `DI_LIFETIME` | `scoped` | durata de viață a serviciilor: `singleton` / `scoped` / `transient` |
| `LOG_LEVEL`, `LOG_DIR`, `LOG_ARCHIVE_DAYS` | `TRACE`, `logs/`, `30` | jurnalul din fișier (arhivare zilnică) |
| `BROKER` | `inline` | `inline` (Worker intern, fără RabbitMQ) / `memory` / `rabbitmq` |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/%2F` | adresa RabbitMQ |
| `EMAIL_OUTBOX_DIR`, `WORKER_DELAY_SECONDS` | `outbox/`, `0` | unde scrie Worker-ul chitanțele; întârziere simulată |

## Mesagerie cu RabbitMQ (opțional)

Implicit (`BROKER=inline`) aplicația rulează fără Docker: chitanțele sunt procesate de un Worker intern. Pentru brokerul real:

```powershell
docker compose -f docker-compose.rabbitmq.yml up -d        # interfața: http://localhost:15672 (guest / guest)
$env:BROKER = "rabbitmq"

# două instanțe ale aplicației (cache-ul se invalidează între ele prin exchange-ul fanout)
python -m waitress --listen=127.0.0.1:8001 config.wsgi:application
python -m waitress --listen=127.0.0.1:8002 config.wsgi:application

# unul sau mai multe Worker-e (ferestre separate)
python manage.py run_worker --name w1 --delay 2
python manage.py run_worker --name w2 --delay 2
```

Starea cozilor (inclusiv coada de mesaje respinse, DLQ) și a exchange-ului: `GET /api/messaging` (administrator) sau interfața RabbitMQ.

## API – exemple

```powershell
# autentificare -> token
curl -X POST http://127.0.0.1:8000/api/login -H "Content-Type: application/json" -d '{"username":"mihai","password":"parola123"}'

# apel protejat
curl http://127.0.0.1:8000/api/users/2 -H "Authorization: Bearer <token>"
```

Reguli: fără token = `401`; alt utilizator în rută = `403`; operațiile pe planuri (POST / PUT / DELETE), `/api/users` și `/api/admin/*` sunt doar pentru administrator;
catalogul de povești și planurile (GET) sunt publice. Lista completă a rutelor este în `web_mvc/urls.py`.

## Teste

```powershell
python manage.py test web_mvc        # 185 de teste; folosesc o bază temporară, baza reală nu e modificată
```

Acoperă controllerele, serviciile, API-ul și autentificarea, moderarea, forumul, ștergerea fizică și logică, injectarea dependențelor, cache-ul, jurnalul,
regulile de code review și mesageria (evenimente, comandă cu Worker și DLQ, fanout, RabbitMQ cu bibliotecă simulată).

## Structura proiectului

```
config/                    setări, rute, WSGI
librarie_modele/           entitățile (models.py) și migrările
nivel_acces_date/          accesori la date (ORM)
servicii/                  logica de business, DI, cache, jurnal, evenimente
servicii/messaging/        evenimente tipizate, comenzi, brokere, Worker
web_mvc/                   controllere API și MVC, ViewModel-uri, șabloane, interfețele Vue, teste
docker-compose.rabbitmq.yml  RabbitMQ pentru dezvoltare
requirements.txt           dependențele Python
```
