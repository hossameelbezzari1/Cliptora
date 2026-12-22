# CLIPTORA · Ligne de commande

[Installation et build](APP.md) · [Configuration](CONFIG.md)

Depuis la racine du projet, activez l'environnement Python dans chaque nouveau terminal PowerShell. Si l'activation est bloquée, remplacez `python` par `.\.venv\Scripts\python.exe` dans les exemples.

```powershell
Set-Location C:\xampp\htdocs\CLIPTORA
.\.venv\Scripts\Activate.ps1
python console about
```

## Trouver une commande

| Besoin | Application | Workflows |
| --- | --- | --- |
| Afficher le catalogue | `python console list` | `python workflow capabilities` |
| Filtrer par domaine | `python console list timeline` | `python workflow capabilities --group runs` |
| Lire les arguments et options | `python console project:create --help` | `python workflow run --help` |
| Obtenir le schéma JSON | `python console command:describe project:create --json` | `python workflow command:describe run --json` |

`python workflow list` interroge les **workflows du compte connecté**. Pour trouver une commande, utilisez `capabilities`. L'aide indique les droits requis (`Auth`), les effets de la commande (`Side Effect`) et les éventuelles confirmations.

## Diagnostiquer l'application

| Commande | Ce qu'elle vérifie |
| --- | --- |
| `python console about` | Version, environnement, URL et interpréteur Python |
| `python console config:validate` | Validité de la configuration et avertissements |
| `python console config:show app.name` | Valeur effective d'une clé |
| `python console health` | Connexion SQL, stockage, outils média et maintenance |
| `python console doctor` | Tables, disques et disponibilité de FFmpeg et FFprobe |
| `python console route:list --method GET --path projects` | Routes GET dont le chemin contient `projects` |
| `python console storage:list` | Emplacements et visibilité des disques |
| `python workflow doctor` | Moteur, registre des nœuds et dépendances des workflows |

## Migrations

Vérifiez la connexion [MySQL](CONFIG.md#installation-locale) et sauvegardez les données importantes avant une mise à jour. Les commandes suivantes supposent que la base existe déjà.

```powershell
python console migrate:status
python console migrate --dry-run
```

Après vérification du plan, appliquez les changements et consultez le nouvel état.

```powershell
python console migrate
python console migrate:status
```

Sans configuration Alembic, [la commande de migration](../app/console/commands/DatabaseCommands.py) crée les tables SQLAlchemy manquantes et enregistre les fichiers de [database/migrations](../database/migrations/) dans `schema_migrations`. Ce mode peut enregistrer un fichier même si une instruction SQL a échoué. Pour une base existante, vérifiez aussi les tables et colonnes attendues.

## Compte et projets

Pour une commande marquée `user` ou `admin`, [la console](../app/console/Auth.py) peut lire un jeton de session via `CONSOLE_AUTH_TOKEN` ou les variables `CONSOLE_USER_EMAIL` et `CONSOLE_USER_PASSWORD`. Ces variables appartiennent au processus PowerShell. Le jeton est prioritaire.

Pour vous connecter sans écrire le mot de passe dans l'historique, ouvrez une session PowerShell dédiée et utilisez la boîte de dialogue de saisie.

```powershell
$account = Get-Credential -Message "Compte CLIPTORA (adresse e-mail et mot de passe)"
$env:CONSOLE_USER_EMAIL = $account.UserName
$env:CONSOLE_USER_PASSWORD = $account.GetNetworkCredential().Password
python console project:list --json
```

Le mot de passe reste accessible aux processus lancés depuis ce terminal. Fermez la session après utilisation ou retirez les variables avec les commandes en fin de section.

Pour prévisualiser un nouveau projet vertical, exécutez la commande suivante. Retirez `--dry-run` pour créer le projet.

```powershell
python console project:create "Vidéo verticale" --width 1080 --height 1920 --fps 30 --dry-run
```

Remplacez `12` par l'identifiant d'un projet renvoyé par `project:list`.

```powershell
python console project:show 12 --json
python console media:list 12 --json
python console timeline:show 12 --json
python workflow list --project 12 --json
```

Quand vous avez terminé les opérations authentifiées, y compris celles de la section suivante, nettoyez le terminal.

```powershell
Remove-Item Env:CONSOLE_USER_EMAIL, Env:CONSOLE_USER_PASSWORD -ErrorAction SilentlyContinue
Remove-Variable -Name account -ErrorAction SilentlyContinue
```

## Workflows

### Examiner un fichier local

Pour rechercher un type de nœud ou valider un fichier exporté, aucune connexion au compte n'est nécessaire. Remplacez le chemin par celui de votre fichier JSON.

```powershell
python workflow node:search telegram --json
python workflow validate .\mon-workflow.json --json
```

La validation accepte un tableau de nœuds ou un objet contenant `nodes`. Elle contrôle la définition sans lancer le workflow. La commande `node:schema` prend le champ `type` d'un nœud en argument.

### Préparer puis suivre une exécution

Reconnectez-vous si nécessaire. Dans cet exemple, `42` désigne un workflow et `87` une exécution. Récupérez ces identifiants séparément.

```powershell
python workflow list --json
python workflow show 42 --json
python workflow run 42 --dry-run --json
```

Pour lancer réellement le workflow, vérifiez la cible et les comptes configurés. Les nœuds peuvent appeler des services externes, publier des contenus ou modifier des fichiers. La commande suivante attend la fin du traitement.

```powershell
python workflow run 42 --json
```

Dans [la façade actuelle](../app/workflows/WorkflowFacade.py), `--queue` enregistre une exécution en attente sans la transmettre à Celery. Pour suivre une exécution en cours, ouvrez un second terminal authentifié. Relevez son identifiant dans `run:list` pour consulter son état et retrouver le nœud en erreur.

```powershell
python workflow run:list --workflow 42 --limit 5 --json
python workflow run:status 87 --json
python workflow run:logs 87 --json
python workflow run:errors 87 --json
```

## Workers

Lancez uniquement les processus nécessaires, chacun dans son terminal. `start.bat` lance déjà le planificateur et le worker Telegram.

| Fonction | Démarrage manuel | Contrôle |
| --- | --- | --- |
| Déclencheurs planifiés | `python -m app.workers.ScheduleRunner` | `python workflow scheduler:status` |
| Messages Telegram | `python -m app.workers.TelegramWorkflowRunner` | Vérifiez le bot et ses permissions dans `/settings/telegram`. |
| File Celery avec Redis | `python workflow worker:start` | `python workflow worker:status` |

La [file locale](CONFIG.md#workflows-et-services) fonctionne sans worker Celery. Pour consulter les exécutions en attente, utilisez `python workflow queue:status`.

## Automatiser un contrôle

`--json` renvoie notamment `ok`, `command`, `exit_code`, `message` et `data`. PowerShell permet de filtrer les résultats sans analyser le texte affiché.

```powershell
$result = python workflow capabilities --group runs --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw $result.message }
$result.data.commands | Select-Object name, auth, side_effect
```

- `--input fichier.json` charge les arguments au format JSON. `--input -` lit l'entrée standard.
- `--json --output resultat.json` écrit aussi la réponse dans un fichier. Le fichier cible est remplacé.
- `--no-interaction` désactive les questions interactives. `--yes` confirme les opérations qui demandent une confirmation.
- `--dry-run` dépend de l'implémentation de chaque commande. Les exemples de simulation ci-dessus concernent les commandes qui le prennent en charge.

Les [codes de sortie](../app/console/Command.py) permettent de traiter les erreurs dans un script.

| Code | Signification |
| --- | --- |
| `0` | Succès |
| `1` | Erreur d'exécution |
| `2` | Argument ou donnée invalide |
| `3` | Identité absente ou droits insuffisants |
| `4` | Ressource introuvable |
| `5` | Conflit |
| `130` | Annulation |
