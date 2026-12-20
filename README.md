# CLIPTORA — Architecture et conventions

## 1. Objectif

Adopter une architecture de projet unique inspirée de Laravel + Inertia.js, sans dossiers racine `backend/` et `frontend/`, tout en conservant FastAPI, Python, React, TypeScript, Vite, Tailwind CSS, MySQL et Docker.

Cette architecture vise à réduire la duplication, centraliser les responsabilités, limiter la fragmentation et faciliter la maintenance.

> Il s'agit de l'architecture cible. Son application doit être précédée d'un audit du dépôt existant. Inertia.js n'est pas une nouvelle dépendance requise.

## 2. Structure du projet

```text
CLIPTORA/
├── app/
│   ├── Core/
│   ├── Http/
│   │   ├── Controllers/
│   │   ├── Middleware/
│   │   ├── Requests/
│   │   └── Resources/
│   ├── Models/
│   ├── Services/
│   │   ├── Media/
│   │   ├── Editor/
│   │   ├── Credentials/
│   │   └── Storage/
│   ├── Integrations/
│   │   ├── Browser/
│   │   ├── Telegram/
│   │   ├── YouTube/
│   │   ├── OpenAI/
│   │   ├── Gemini/
│   │   ├── Qwen/
│   │   └── Ollama/
│   ├── Workflow/
│   │   ├── Engine/
│   │   ├── Nodes/
│   │   ├── Expressions/
│   │   └── Registry.py
│   ├── Jobs/
│   ├── Events/
│   ├── Listeners/
│   ├── Exceptions/
│   ├── Policies/
│   ├── Enums/
│   └── Support/
├── bootstrap/
│   └── app.py
├── config/
│   └── filesystems.py
├── database/
│   ├── migrations/
│   └── seeders/
├── extension/
├── public/
│   └── build/
├── resources/
│   ├── css/
│   │   └── app.css
│   └── js/
│       ├── components/
│       ├── pages/
│       ├── layouts/
│       ├── hooks/
│       ├── lib/
│       ├── services/
│       ├── stores/
│       ├── types/
│       ├── assets/
│       ├── app.tsx
│       └── routes.tsx
├── routes/
│   ├── api.py
│   ├── web.py
│   └── webhooks.py
├── storage/
├── tests/
│   ├── Unit/
│   ├── Feature/
│   └── Frontend/
├── scripts/
├── docker/
├── docs/
├── .github/
├── .gitignore
├── .env.example
├── AGENTS.md
├── README.md
├── main.py
├── index.html
├── requirements.txt
├── alembic.ini
├── pytest.ini
├── package.json
├── package-lock.json
├── tsconfig.json
├── vite.config.ts
├── Dockerfile
└── docker-compose.yml
```

Les dossiers illustrent les responsabilités cibles. Ne pas créer de dossiers vides ni de fichiers artificiels pour reproduire mécaniquement l'arborescence.

## 3. Organisation Python — Laravel style

| Emplacement | Responsabilité |
| --- | --- |
| app/Core | Configuration, base de données, sécurité, journalisation et infrastructure fondamentale |
| app/Http/Controllers | Traitement HTTP et délégation aux services |
| app/Http/Requests | Validation des entrées avec Pydantic |
| app/Http/Resources | Sérialisation et schémas de réponse |
| app/Http/Middleware | Middleware HTTP |
| app/Models | Modèles SQLAlchemy et relations |
| app/Services | Logique métier réutilisable |
| app/Integrations | Adaptateurs et clients de services externes |
| app/Workflow | Moteur, expressions, registre et nodes du workflow |
| app/Jobs | Tâches asynchrones ou de longue durée |
| app/Events, app/Listeners | Événements et réactions découplées si nécessaires |
| app/Policies | Autorisations |
| app/Support | Utilitaires réellement partagés |
| bootstrap | Initialisation et assemblage de l'application |
| routes | Déclaration des routes HTTP et webhooks |
| database | Migrations Alembic et données initiales |

### Dépendances

```text
Routes → Controllers → Services → Models / Integrations
                              → Workflow / Storage
Workflow Nodes → Services / Integrations
```

- Les contrôleurs délèguent la logique métier.
- Les intégrations ne dépendent pas des contrôleurs ni des pages.
- Les nodes ne réimplémentent pas les clients API, accès aux fichiers ou services multimédias.
- Les repositories ne sont créés que lorsqu'une abstraction d'accès aux données apporte une valeur réelle.
- Une responsabilité doit avoir une seule implémentation canonique.

## 4. Organisation React — Inertia style

```text
resources/js/
├── pages/
│   ├── auth/
│   ├── dashboard/
│   ├── projects/
│   │   ├── index.tsx
│   │   ├── create.tsx
│   │   ├── edit.tsx
│   │   └── show.tsx
│   ├── workflow/
│   │   ├── index.tsx
│   │   ├── create.tsx
│   │   ├── edit.tsx
│   │   └── runs.tsx
│   ├── editor/
│   ├── credentials/
│   ├── browser/
│   └── settings/
├── components/
│   ├── ui/
│   ├── shared/
│   │   ├── CodeEditor.tsx
│   │   ├── JsonViewer.tsx
│   │   ├── FilePicker.tsx
│   │   └── ThemeToggle.tsx
│   ├── workflow/
│   │   ├── WorkflowCanvas.tsx
│   │   ├── WorkflowTopbar.tsx
│   │   ├── WorkflowNode.tsx
│   │   ├── WorkflowNodeEditor.tsx
│   │   ├── WorkflowRuns.tsx
│   │   ├── ToolLibrary.tsx
│   │   ├── NodeProgress.tsx
│   │   └── schema/
│   │       ├── SchemaRenderer.tsx
│   │       ├── registry.ts
│   │       └── widgets.tsx
│   ├── editor/
│   │   ├── EditorTopbar.tsx
│   │   ├── Preview.tsx
│   │   ├── Timeline.tsx
│   │   ├── InspectorPanel.tsx
│   │   ├── LibraryPanel.tsx
│   │   ├── timeline/
│   │   └── preview/
│   ├── projects/
│   ├── credentials/
│   ├── browser/
│   └── media/
├── layouts/
├── hooks/
├── lib/
├── services/
├── stores/
├── types/
├── assets/
├── app.tsx
└── routes.tsx
```

| Dossier | Rôle |
| --- | --- |
| pages | Pages associées aux routes ; composition de composants |
| components/ui | Primitives UI réutilisables |
| components/shared | Composants fonctionnels communs |
| components/{module} | Composants propres au métier |
| layouts | Structures communes des pages |
| hooks | Logique React réutilisable |
| lib | Fonctions utilitaires indépendantes de React |
| services | Client HTTP et opérations API |
| stores | États partagés |
| types | Contrats TypeScript |
| assets | Ressources intégrées au frontend |

Les pages restent légères. Ne pas reproduire les composants partagés dans plusieurs modules. Définir une seule instance de client API et centraliser la gestion des erreurs HTTP et de l'authentification.

## 5. Workflow : configuration et rendu centralisés

```text
app/Workflow/
├── Engine/
│   ├── Executor.py
│   ├── Scheduler.py
│   ├── Context.py
│   └── Progress.py
├── Nodes/
│   ├── BaseNode.py
│   ├── Core/
│   ├── AI/
│   ├── Audio/
│   ├── Video/
│   ├── Image/
│   ├── Transcript/
│   ├── Browser/
│   ├── Telegram/
│   ├── YouTube/
│   ├── Logic/
│   └── Output/
├── Expressions/
└── Registry.py
```

- Python est la source de vérité des schémas de nodes : champs, onglets, valeurs par défaut, conditions, types, entrées, sorties, validation et widgets.
- Le registre expose ces configurations à React.
- Le frontend utilise un moteur de rendu générique de schéma et un registre de widgets.
- Ne pas créer un éditeur React spécifique à chaque node si un widget partagé permet de répondre au besoin.
- Les variantes de petites opérations apparentées peuvent partager un fichier Python tout en restant des nodes indépendantes dans le registre.
- Centraliser progression, annulation, retries, journalisation, artifacts, expressions et exécution dans le moteur existant.

## 6. Storage — Laravel Filesystem style

### Arborescence

```text
storage/
├── app/
│   ├── private/
│   │   ├── blobs/
│   │   ├── users/
│   │   ├── projects/
│   │   │   └── {project_uuid}/
│   │   │       ├── previews/
│   │   │       ├── proxies/
│   │   │       └── exports/
│   │   ├── workflows/
│   │   │   └── {workflow_uuid}/
│   │   │       └── runs/
│   │   │           └── {run_uuid}/
│   │   │               └── artifacts/
│   │   │                   └── {node_id}/
│   │   └── browser/
│   │       ├── profiles/
│   │       └── sessions/
│   └── public/
│       ├── avatars/
│       └── thumbnails/
├── cache/
│   ├── ai/
│   ├── media/
│   ├── transcripts/
│   └── workflow/
├── models/
│   ├── llm/
│   ├── whisper/
│   ├── tts/
│   └── other/
├── logs/
└── temp/
    ├── uploads/
    ├── downloads/
    └── processing/
```

### Responsabilités

- `blobs/` : objets multimédias canoniques, originaux et résultats réutilisables lorsque la déduplication est activée.
- `projects/` : résultats et dérivés propres aux projets. Les originaux partagés sont référencés en base, pas recopiés.
- `workflows/.../artifacts/` : résultats propres à une exécution, organisés par node ; les gros médias partageables peuvent être référencés comme objets.
- `browser/` : profils et fichiers de sessions privés, isolés par utilisateur.
- `public/` : uniquement les fichiers explicitement publics.
- `cache/` : données dérivées régénérables.
- `models/` : modèles IA locaux téléchargés ou importés.
- `temp/` : fichiers intermédiaires pouvant être supprimés après traitement.

Aucun média privé ne doit être servi directement depuis le répertoire public. Les avatars et miniatures sensibles restent privés.

### Service centralisé

```text
app/Services/Storage/
├── StorageManager.py
├── StorageDisk.py
├── StorageCleaner.py
└── Drivers/
    ├── LocalDriver.py
    └── S3Driver.py
config/filesystems.py
```

Le driver S3 est une extension optionnelle, à implémenter uniquement lorsque nécessaire.

| Disk | Destination logique |
| --- | --- |
| local | storage/app/private |
| blobs | storage/app/private/blobs |
| projects | storage/app/private/projects |
| workflows | storage/app/private/workflows |
| public | storage/app/public |
| cache | storage/cache |
| temp | storage/temp |
| models | storage/models |
| s3 | Stockage objet distant optionnel |

Interface conceptuelle inspirée de Laravel :

```python
Storage.disk("projects").put(path, content)
Storage.disk("workflows").get(path)
Storage.disk("temp").delete(path)
Storage.disk("public").url(path)
Storage.disk("local").exists(path)
Storage.disk("cache").size(path)
```

Le service doit permettre les transferts par flux pour les gros fichiers vidéo, les écritures atomiques, la résolution des chemins, la vérification des quotas, la lecture, le téléchargement et la suppression sécurisée.

### Déduplication multimédia

Option cible : Content-Addressable Storage (CAS) avec SHA-256.

```text
Fichier original
     │
     ▼
Calcul SHA-256 + taille
     │
     ▼
Objet canonique dans le stockage privé
     │
     ├── Référence Project A
     ├── Référence Project B
     └── Référence Workflow Run C
```

- Éviter les copies physiques inutiles.
- Utiliser des objets immuables et des références en base de données.
- Conserver au minimum l'identifiant de l'objet, le disk, la clé relative, le hash, la taille et le type MIME ainsi que les relations de propriété.
- Garantir l'isolation des autorisations entre utilisateurs même si les octets sont mutualisés.
- Ne jamais supprimer un objet tant qu'une référence valide ou une exécution active en dépend.
- Gérer les écritures concurrentes et nettoyer les objets orphelins après validation et délai de grâce.
- Éviter de recopier un gros artifact lorsqu'une référence à l'objet existant suffit.

### Rétention et nettoyage

- Originaux et exports : conservation selon les préférences et références utilisateur.
- Artifacts : durée de conservation configurable.
- Cache : expiration et éviction configurables.
- Temp : nettoyage automatique après exécution et délai de grâce.
- Exécutions actives : aucune suppression de fichiers nécessaires.
- Logs : rotation et rétention configurables.

### Sécurité et portabilité

- Enregistrer des clés ou chemins relatifs en base, jamais des chemins absolus Windows ou Docker.
- Résoudre les chemins par disk, bloquer la traversée de répertoires et les liens symboliques non autorisés.
- Valider la taille et le type des fichiers selon l'usage.
- Stocker les API keys et credentials dans le système existant de credentials chiffrés en base ; ne pas les dupliquer dans des fichiers publics ou des logs.
- Appliquer un contrôle d'accès par utilisateur/projet pour chaque lecture et écriture privée.
- Utiliser des volumes persistants Docker pour la base, les fichiers applicatifs et les modèles.
- Exclure du Git les données, logs, médias, secrets, caches et grosses ressources locales ; conserver uniquement les fichiers nécessaires à la structure et à la configuration non sensible.
- Le montage public doit exposer exclusivement le disk public, jamais tout le dossier storage.

## 7. Règles anti-duplication et conventions

1. Rechercher et réutiliser une implémentation existante avant d'en créer une nouvelle.
2. Un fichier sert une responsabilité cohérente, pas nécessairement une seule fonction.
3. Ne pas découper arbitrairement par nombre de lignes et ne pas créer de wrappers sans utilité.
4. Ne pas introduire de dépendance ou abstraction uniquement pour imiter Laravel.
5. Regrouper le code métier par domaine au sein de chaque catégorie.
6. Centraliser la configuration dans les modules prévus ; éviter les constantes, types et schémas redondants.
7. Fusionner les implémentations identiques après vérification des différences fonctionnelles.
8. Supprimer le code mort uniquement après vérification des imports, registres, routes et usages dynamiques.
9. Conserver les conventions existantes lorsqu'elles sont cohérentes ; éviter les renommages massifs sans bénéfice.
10. Côté frontend : dossiers et pages en minuscules, composants métier en PascalCase, primitives UI et hooks en kebab-case.
11. Côté Python : conserver le style PascalCase déjà utilisé dans CLIPTORA ; les modules et packages nouveaux peuvent suivre une convention uniforme validée avant migration.
12. Aucun fichier .bak ou copie de secours ; Git assure le versionnement.

## 8. Développement et production

- Une seule racine Git.
- Les dépendances Python et JavaScript restent distinctes, avec leurs manifestes à la racine.
- En développement, FastAPI et Vite peuvent tourner séparément.
- En production, Vite compile les ressources vers public/build ; FastAPI sert les assets publics et la SPA selon les routes prévues.
- Les routes API conservent leur préfixe et ne doivent pas être interceptées par le fallback SPA.

Exemples de commandes depuis la racine, après adaptation de la configuration :

```powershell
pip install -r requirements.txt
npm install
alembic upgrade head
uvicorn main:app --reload --port 8000
# Dans un deuxième terminal :
npm run dev
# Compilation des ressources :
npm run build
```

## 9. Plan de migration sécurisé

1. Auditer l'arborescence, imports, routes, scripts, registres, variables de configuration, builds et volumes existants.
2. Identifier les duplications, les fichiers inutilisés et les conflits de chemins ; établir un inventaire de déplacement.
3. Mettre à jour les points d'entrée, les chemins Vite, TypeScript, Tailwind, Python, Alembic, Docker et GitHub Actions.
4. Déplacer les fichiers par lots cohérents ; adapter les imports et les références.
5. Centraliser le stockage progressivement ; migrer les références existantes sans perdre les médias ni les credentials.
6. Vérifier les chemins privés/publics, la déduplication et la rétention avant d'autoriser le nettoyage automatique.
7. Exécuter les tests Python, les tests workflows, les tests frontend, le typecheck et le build.
8. Vérifier les fonctionnalités réelles : édition vidéo, workflow, credentials, navigateur et stockage.
9. Supprimer les anciens chemins et fichiers uniquement après validation des usages et des tests.
10. Git : pull --ff-only avant modification, commit ciblé après validation, puis push selon les conventions convenues pour CLIPTORA. Ne pas inclure les changements sans rapport.

Cette documentation fixe une architecture cible ; elle ne certifie pas que le dépôt actuel a déjà été migré ou que tous les services proposés sont implémentés.