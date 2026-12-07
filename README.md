# Swarm Todo – Docker Swarm projektfeladat

Egyszerű, többkonténeres feladatkezelő webalkalmazás, amely **Docker Swarm** stackként fut.
A felhasználó feladatokat hozhat létre, listázhat, készre jelölhet és törölhet; az adatok PostgreSQL-ben tárolódnak.

**Nyilvános URL (bemutató idején):** `<https://xxxx.trycloudflare.com>`

> A Cloudflare Quick Tunnel URL ideiglenes, a bemutató előtt frissítve.

## Architektúra

```mermaid
flowchart LR
    U[Felhasználó / böngésző] -->|HTTPS| CF[Cloudflare Quick Tunnel]
    CF -->|http://localhost:8080| FE

    subgraph Swarm["Docker Swarm stack: projekt"]
        subgraph FN["frontend-net (overlay)"]
            FE["frontend<br/>nginx · 2 replika<br/>publikált port: 8080"]
            API["api<br/>Flask + Gunicorn · 2-3 replika"]
        end
        subgraph BN["backend-net (overlay, internal)"]
            API2((api))
            DB[("db<br/>PostgreSQL 16 · 1 replika")]
        end
    end

    FE -->|"/api/* → http://api:5000"| API
    API2 -->|"db:5432"| DB
    DB --- V[("volume: db-data")]
    S[["Docker secret: db_password"]] -.-> API
    S -.-> DB
```

| Service    | Image                                        | Szerep                                                      | Replika        | Hálózat                   |
| ---------- | -------------------------------------------- | ----------------------------------------------------------- | -------------- | ------------------------- |
| `frontend` | `h4ndr4as/swarm-todo-frontend:1.0.0` (saját) | Webes felület, reverse proxy, egyetlen belépési pont (8080) | 2              | frontend-net              |
| `api`      | `h4ndr4as/swarm-todo-api:1.0.0` (saját)      | REST API, üzleti logika, állapotmentes                      | 2 (skálázható) | frontend-net, backend-net |
| `db`       | `postgres:16.6-alpine`                       | Tartós adattárolás                                          | 1              | backend-net               |

**Főbb tervezési döntések**

- **Név alapú kommunikáció:** a frontend `http://api:5000`-en, az API `db` hoszton éri el a következő réteget (Swarm DNS + VIP terheléselosztás).
- **Csak a frontend publikált**, az API és az adatbázis kívülről nem érhető el.
- **Két overlay hálózat:** a frontend nem látja az adatbázist; a `backend-net` `internal`, nincs kimenő internet.
- **Docker secret:** az adatbázis-jelszó a `/run/secrets/db_password` fájlból olvasódik, nincs a repóban és környezeti változóban sem.
- **Healthcheck** mindhárom service-en, `restart_policy: any`, rolling update `start-first` sorrenddel.
- **Rögzített image-verziók** (`1.0.0`, `16.6-alpine`, `1.27.3-alpine`, `3.12.8-slim`), nem `latest`.
- Az API konténer **nem root** felhasználóként fut.

## Könyvtárszerkezet

```
swarm-todo/
├── api/            Flask backend (app.py, requirements.txt, Dockerfile)
├── frontend/       nginx konfiguráció, index.html, Dockerfile
├── docs/           tesztkimenetek (evidence/) és képernyőképek (screenshots/)
├── stack.yml       Swarm stackfájl
└── README.md
```

## API végpontok

| Metódus | Útvonal           | Leírás                            |
| ------- | ----------------- | --------------------------------- |
| GET     | `/api/health`     | Állapot + kiszolgáló replika neve |
| GET     | `/api/todos`      | Feladatok listája                 |
| POST    | `/api/todos`      | Új feladat (`{"title": "..."}`)   |
| PATCH   | `/api/todos/<id>` | Kész / nem kész váltás            |
| DELETE  | `/api/todos/<id>` | Törlés                            |

## Előfeltételek

- Docker Engine 24+ (tesztelve: Docker 29.9.3, Windows 11 + WSL2)
- Docker Hub fiók (image-ek feltöltéséhez)
- `cloudflared` a nyilvános eléréshez
- Szabad 8080-as port

## Build és feltöltés

```bash
export DOCKERHUB_USER=h4ndr4as
docker login

docker build -t $DOCKERHUB_USER/swarm-todo-api:1.0.0 ./api
docker build -t $DOCKERHUB_USER/swarm-todo-frontend:1.0.0 ./frontend

docker push $DOCKERHUB_USER/swarm-todo-api:1.0.0
docker push $DOCKERHUB_USER/swarm-todo-frontend:1.0.0
```

> Saját Docker Hub fiók esetén a `stack.yml` image-hivatkozásait is át kell írni.

## Telepítés Docker Swarmra

```bash
# 1. Swarm inicializálása (manager node)
docker swarm init
docker node ls

# 2. Adatbázis-jelszó létrehozása Docker secretként (nem kerül fájlba)
openssl rand -base64 24 | tr -d '\n' | docker secret create db_password -

# 3. Stack telepítése
docker stack deploy -c stack.yml projekt

# 4. Ellenőrzés (kb. 30-60 mp után minden 2/2, 2/2, 1/1)
docker stack services projekt
docker stack ps projekt
```

Az alkalmazás ezután elérhető: http://localhost:8080

## Nyilvános elérés

```bash
cloudflared tunnel --url http://localhost:8080
```

A kimenetben megjelenő `https://....trycloudflare.com` címen az alkalmazás bármilyen hálózatról elérhető, amíg a gép és a tunnel fut.

## Tesztelés

| Teszt         | Parancs / lépés                                     | Eredmény                                                       |
| ------------- | --------------------------------------------------- | -------------------------------------------------------------- |
| Funkcionális  | Feladat felvétele a webes felületen, majd frissítés | Az elem megmarad és visszaolvasható                            |
| Skálázás      | `docker service scale projekt_api=3`                | `3/3`, a `served_by` 3 különböző replikát mutat                |
| Hibatűrés     | `docker kill <api konténer>`                        | A Swarm új taskot indít, a szolgáltatás végig elérhető         |
| Perzisztencia | `docker rm -f <db konténer>`                        | Új DB-konténer indul, az adatok megmaradnak (`db-data` volume) |
| Külső elérés  | Tunnel URL megnyitása mobilinternetről              | Az alkalmazás működik                                          |

A részletes kimenetek: [`docs/evidence/`](docs/evidence/), képernyőképek: [`docs/screenshots/`](docs/screenshots/).

Terheléselosztás ellenőrzése:

```bash
for i in $(seq 1 9); do curl -s http://localhost:8080/api/health; echo; done
```

## Leállítás

```bash
docker stack rm projekt            # a stack eltávolítása (a volume megmarad)
docker volume rm projekt_db-data   # az adatok végleges törlése (opcionális)
docker secret rm db_password
docker swarm leave --force
```

A tunnel leállítása: `Ctrl+C` a `cloudflared` ablakában.

## Ismert korlátozások

- **Egyetlen Swarm node:** a hibatűrés konténerszintű, node kiesése esetén a teljes alkalmazás leáll.
- **Az adatbázis egy replika**, nincs replikáció; a volume a manager node-hoz kötött (`node.role == manager`).
- **Ideiglenes nyilvános URL:** a TryCloudflare címe minden indításkor változik, és csak addig él, amíg a gép és a tunnel fut.
- Nincs felhasználókezelés / authentikáció, a lista minden látogató számára közös (demóalkalmazás).
- A Docker Hub image-ek publikusak (titkot nem tartalmaznak).
