# CLIPTORA · Configuration

[Démarrage de l'application](APP.md) · [Commandes CLI](CLI.md)

Le backend lit le fichier `.env` à la racine du projet. Utilisez [le modèle local](../.env.example) comme référence pour les variables disponibles. [Settings](../app/core/Config.py) définit les types, les valeurs par défaut et les anciens noms acceptés. Le [registre de configuration](../config/__init__.py) regroupe les valeurs par domaine.

## Installation locale

### 1. Créer le fichier et choisir la clé

Depuis la racine, copiez le modèle si le fichier est absent.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

Pour une **nouvelle installation**, générez une clé aléatoire avec la commande suivante et affectez la valeur obtenue à `APP_KEY` dans `.env`.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Le [service de chiffrement](../app/core/Encryption.py) exige au moins 32 caractères pour enregistrer les identifiants des services. Conservez la même clé pour l'API et les workers qui accèdent à ces identifiants. Remplacer la clé sur une installation existante peut rendre les identifiants enregistrés illisibles. Gardez `.env` et la valeur générée hors de Git et des captures d'écran.

### 2. Relier le navigateur à l'API

Pour le [démarrage manuel](APP.md), vérifiez ces valeurs dans le fichier existant.

```dotenv
APP_ENV=development
APP_DEBUG=true
APP_URL=http://localhost:5173
APP_BACKEND_URL=http://127.0.0.1:8000
APP_MAINTENANCE_MODE=false
```

- `APP_URL` correspond à l'origine visible dans le navigateur, avec le protocole et le port. Elle intervient dans [CORS](../config/cors.py) et les liens envoyés par e-mail.
- `APP_BACKEND_URL` indique à [Vite](../vite.config.ts) où envoyer les requêtes de développement.
- `start.bat` affecte ces deux variables aux processus qu'il démarre en fonction des ports libres. Utilisez les adresses qu'il affiche.
- `APP_MAINTENANCE_MODE=true` renvoie une réponse HTTP 503 pour les requêtes ordinaires. `/api/v1/health` reste accessible et indique la valeur de `maintenance`.

### 3. Choisir la connexion MySQL

**Une `DATABASE_URL` non vide est prioritaire sur les champs `DB_*`.** Le modèle contient les deux. Pour régler MySQL depuis les champs séparés, videz la ligne `DATABASE_URL`, puis adaptez le compte et le port à votre installation XAMPP.

```dotenv
DATABASE_URL=
DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=cliptora_v2
DB_USERNAME=root
DB_PASSWORD=
DB_CHARSET=utf8mb4
```

L'exemple suppose un compte local sans mot de passe. Si votre serveur exige un mot de passe, renseignez-le dans `DB_PASSWORD`. Si vous disposez déjà d'une URL SQLAlchemy fournie par votre hébergeur, utilisez-la directement dans `DATABASE_URL`.

### 4. Vérifier les valeurs actives

```powershell
.\.venv\Scripts\python.exe console config:show app.url
.\.venv\Scripts\python.exe console config:show app.backend_url
.\.venv\Scripts\python.exe console config:validate
.\.venv\Scripts\python.exe console health
```

`config:validate` vérifie les paramètres. `health` tente une connexion à la base, qui doit déjà exister. Pour la créer, suivez la [première installation](APP.md#première-installation-sous-windows). Évitez de partager un export complet de configuration qui pourrait contenir des URL avec identifiants.

## Interface et identité visuelle

| Réglage | Variables |
| --- | --- |
| Nom, description et version | `APP_NAME`, `APP_TAGLINE`, `APP_DESCRIPTION`, `APP_VERSION` |
| Logos, icône et couleur | `APP_LOGO`, `APP_LOGO_DARK`, `APP_FAVICON`, `APP_PRIMARY_COLOR` |
| Langue et fuseau horaire | `APP_LOCALE`, `APP_FALLBACK_LOCALE`, `APP_TIMEZONE` |
| Surcharge du frontend | `VITE_APP_NAME`, `VITE_APP_TAGLINE`, `VITE_APP_VERSION` |

Placez par exemple le logo dans `public/assets/logo.png` et donnez à `APP_LOGO` la valeur `/assets/logo.png`. Vite utilise les valeurs `VITE_APP_*` définies pour l'interface avant leurs équivalents `APP_*`. Les variables `VITE_*` peuvent être lues dans le navigateur. Réservez-les aux informations publiques.

## Sessions, stockage et journaux

| Domaine | Réglages à vérifier |
| --- | --- |
| [Sessions](../config/session.py) | `SESSION_LIFETIME_DAYS=14`, `SESSION_COOKIE=cliptora_session` et `CSRF_COOKIE=cliptora_csrf` dans le modèle. |
| Cookies | `SESSION_SAME_SITE=lax`. Si `SESSION_SECURE_COOKIE` reste vide, le mode `APP_ENV=production` active les cookies sécurisés. Utilisez HTTPS en production et désactivez `APP_DEBUG`. |
| [Disques](../config/filesystems.py) | `FILESYSTEM_DISK=local` et `STORAGE_DIR=storage`. Un chemin relatif part de la racine du projet. `storage/app/public/` correspond à `/storage`. Les fichiers privés restent dans `storage/app/private/`. |
| Envois de fichiers | `MAX_UPLOAD_MB=250` pour la limite générale et `WORKFLOW_MAX_UPLOAD_MB=4096` pour les workflows. Vérifiez aussi les limites du proxy éventuel. |
| [Journaux](../config/logging.py) | Avec `LOG_CHANNEL=single` et `LOG_FILE` vide, le chemin configuré est `storage/logs/cliptora.log`. Ajustez `LOG_LEVEL` selon le diagnostic. |

## Workflows et services

| Service | Configuration |
| --- | --- |
| File d'exécution | `QUEUE_CONNECTION=local` utilise les tâches de fond de l'application. Avec `celery`, configurez `REDIS_URL` et démarrez le [worker Celery](CLI.md#workers). |
| Nœud HTTP Request | `WORKFLOW_HTTP_ALLOWED_HOSTS` accepte des noms d'hôtes exacts séparés par des virgules, sans protocole ni chemin. Une liste vide bloque les destinations. Le [client HTTP](../app/helpers/Http.py) accepte les hôtes publics en HTTPS sur le port 443. |
| Telegram | Configurez le bot, ses identifiants et les autorisations dans `/settings/telegram`. Le lanceur accepte aussi `TELEGRAM_BOT_TOKEN`. Évitez de démarrer deux workers pour le même bot. |
| OpenAI | `OPENAI_API_KEY` et `OPENAI_MODEL` concernent le backend. Vérifiez aussi l'identifiant de service choisi dans le nœud. |
| Ollama | `OLLAMA_BASE_URL` vaut par défaut `http://127.0.0.1:11434`. Consultez `OLLAMA_ALLOWED_HOSTS` si le service est distant. |
| [E-mail](../config/mail.py) | Pour la récupération du compte, renseignez `MAIL_HOST`, `MAIL_PORT`, `MAIL_ENCRYPTION` (`starttls` ou `ssl`), `MAIL_FROM_ADDRESS` et les identifiants du relais. Gardez `ALLOW_LOCAL_RESET_LINKS=false` sur toute installation partagée. |

## Docker Compose

Utilisez [le modèle Docker](../.env.docker.example) pour créer `.env.docker` et remplacez les valeurs d'exemple. [Compose](../docker-compose.yml) transmet ses propres variables aux conteneurs, dont `MYSQL_ROOT_PASSWORD`, `CLIPTORA_SECRET_KEY`, `CLIPTORA_ENVIRONMENT`, `FRONTEND_ORIGIN` et `SMTP_*`.

```powershell
if (-not (Test-Path -LiteralPath .env.docker)) { Copy-Item -LiteralPath .env.docker.example -Destination .env.docker }
```

Après avoir renseigné le fichier, démarrez les services depuis la racine. Libérez au préalable les ports utilisés par une éventuelle instance locale.

```powershell
docker compose --env-file .env.docker up -d --build
docker compose --env-file .env.docker ps
```

Le frontend utilise le port `5173`, l'API `8000` et phpMyAdmin `8081`. Depuis Windows, la base Docker répond sur `127.0.0.1:3307`. Depuis le conteneur applicatif, elle répond sur `mysql:3306`.

## Appliquer une modification

- **Backend et workers** — Les paramètres Python sont mis en cache par processus. Attendez la fin des exécutions actives, puis redémarrez les processus concernés.
- **Développement React** — Relancez Vite après une modification du fichier `.env`.
- **Interface compilée** — Relancez `npm run build` pour intégrer les nouvelles valeurs publiques dans `public/build/`.
