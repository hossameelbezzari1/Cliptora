# CLIPTORA · Application

[Commandes CLI](CLI.md) · [Configuration](CONFIG.md)

CLIPTORA réunit un éditeur vidéo, un studio IA et des workflows dans une interface React. FastAPI gère les comptes, les projets, les médias et les exécutions. MySQL conserve les données et le dossier `storage/` contient les fichiers.

## Démarrer une installation existante

Dans XAMPP, démarrez MySQL si votre configuration utilise ce serveur. Ouvrez PowerShell dans le dossier qui contient `package.json`, `console` et `main.py`.

```powershell
Set-Location C:\xampp\htdocs\CLIPTORA
.\start.bat
```

Ouvrez l'adresse **React** affichée dans le terminal. Le [lanceur Windows](../start.bat) cherche des ports libres à partir de `5173` pour React et de `8100` pour FastAPI. Il démarre aussi le planificateur et le worker Telegram. Gardez cette fenêtre ouverte et utilisez `Ctrl+C` pour arrêter les processus.

> Avant de relancer le serveur, laissez finir les workflows actifs. Au démarrage, [FastAPI](../bootstrap/app.py) marque les exécutions `queued` et `running` comme échouées et celles en cours d'annulation comme annulées.

## Première installation sous Windows

Comme repères, le [Dockerfile](../Dockerfile) utilise Python 3.12 et Node.js 22. Prévoyez aussi MySQL et les exécutables `ffmpeg` et `ffprobe` pour les opérations vidéo. Le lanceur Windows cherche FFmpeg dans `C:\ffmpeg\bin` et dans le `PATH`.

1. Depuis la racine du dépôt, installez les dépendances. La copie du modèle préserve un éventuel `.env` existant.

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   npm ci
   if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
   ```

2. Renseignez [la clé, les URL et la connexion MySQL](CONFIG.md#installation-locale) dans `.env`. Vérifiez la base ciblée avant toute initialisation. Le modèle fournit déjà une `DATABASE_URL` qui prend la priorité sur les champs `DB_*`.
3. Pour une nouvelle base MySQL locale, exécutez les commandes suivantes dans l'ordre. Arrêtez-vous à la première erreur.

   ```powershell
   .\.venv\Scripts\python.exe console config:validate
   .\.venv\Scripts\python.exe -m app.init_db
   .\.venv\Scripts\python.exe console migrate:status
   .\.venv\Scripts\python.exe console migrate --dry-run
   ```

   [app.init_db](../app/init_db.py) crée la base si nécessaire, les tables des modèles et les colonnes de l'éditeur. Le compte MySQL doit pouvoir créer la base. Si elle est déjà provisionnée, passez directement au [contrôle des migrations](CLI.md#migrations).
4. Appliquez les migrations en attente avec `.\.venv\Scripts\python.exe console migrate`, puis lancez `.\start.bat`.

## Démarrer uniquement l'API et l'interface

Utilisez deux terminaux à la racine du dépôt, avec le lanceur arrêté. Ces commandes correspondent aux URL du [modèle local](../.env.example).

**Terminal 1 — FastAPI**

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Vite**

```powershell
npm run dev -- --host 127.0.0.1
```

Ouvrez [l'interface](http://localhost:5173) et vérifiez [la réponse de l'API](http://127.0.0.1:8000/api/v1/health). Vite transmet les appels `/api/v1` et `/storage` à `APP_BACKEND_URL`. Pour les tâches programmées ou Telegram, démarrez les [workers nécessaires](CLI.md#workers) dans des terminaux séparés.

## Vérifier un premier projet

1. Connectez-vous sur `/login` ou créez un compte sur `/register`.
2. Dans `/dashboard`, créez un projet et ouvrez l'éditeur. Importez une courte vidéo et placez-la sur la timeline.
3. Rouvrez le projet pour vérifier que le média et le montage sont conservés. Le studio IA se trouve sous `/projects/{id}/ai-studio`.
4. Pour automatiser une tâche, ouvrez un workflow, configurez ses nœuds et vérifiez les identifiants des services utilisés. Retrouvez ensuite les exécutions avec [la CLI workflow](CLI.md#workflows).

## Compiler et tester

Depuis la racine du projet, lancez le build de l'interface.

```powershell
npm run build
```

Le [script npm](../package.json) exécute `tsc --noEmit` puis `vite build`. Vite remplace le contenu de `public/build/` à chaque compilation réussie. Vérifiez que la commande s'est terminée avec le code `0` avant d'utiliser `public/build/index.html`. Un ancien fichier peut subsister si TypeScript s'arrête avant Vite.

| Besoin | Commande |
| --- | --- |
| Isoler une erreur TypeScript | `npm run typecheck` |
| Tester le frontend | `npm test` |
| Tester uniquement la timeline | `npm run test:timeline` |
| Prévisualiser les fichiers compilés | `npm run preview -- --host 127.0.0.1` |
| Installer les outils de test Python | `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` |
| Exécuter les tests Python | `.\.venv\Scripts\python.exe -m pytest` |

La prévisualisation Vite sert les fichiers compilés. Pour tester une session ou les appels API, utilisez le serveur FastAPI avec le proxy de développement.

## Où intervenir dans le code

| Fonction | Points d'entrée |
| --- | --- |
| Démarrage, middleware et cycle de vie | [main.py](../main.py), [bootstrap/app.py](../bootstrap/app.py) |
| Pages et API | [routes web](../routes/web.py), [API](../routes/api.py), [webhooks](../routes/webhooks.py) |
| Interface React et styles | [app.tsx](../resources/js/app.tsx), [pages](../resources/js/pages/), [composants](../resources/js/components/), [CSS](../resources/css/app.css) |
| Traitements et persistance | [Contrôleurs](../app/http/controllers/), [services](../app/services/), [modèles](../app/models/), [migrations](../database/migrations/) |
| Workflows | [Façade](../app/workflows/WorkflowFacade.py), [moteur](../app/workflows/engine/), [nœuds](../app/workflows/nodes/), [workers](../app/workers/) |
| Extension du navigateur | [Guide de l'extension](../extension/README.md) |
