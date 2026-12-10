# Vélo, le réseau V'Lille en ligne de commande

**Vélo** est un outil en ligne de commande écrit en Python qui exploite les données
ouvertes du réseau de vélos en libre-service **V'Lille** (Métropole Européenne de Lille
et Ilévia, flux [GBFS](https://github.com/MobilityData/gbfs)).

Il permet de consulter l'état du réseau en temps réel, de suivre ses stations favorites,
d'être alerté des stations qui posent problème, d'afficher un tableau de bord qui se met
à jour en continu, et d'**enregistrer puis analyser** l'évolution du réseau (le flux GBFS
ne publie aucun historique : c'est l'outil qui le constitue).

**Auteurs :**

- <span style="font-size: 50px">E</span>dgar
- <span style="font-size: 50px">S</span>tefen
- <span style="font-size: 50px">I</span>an
- <span style="font-size: 50px">A</span>llan (n'a pas pu commit en raison d'erreurs relatives à git, 
regarder l'historique des commit pour plus d'informations)

## Sommaire

1. [Installation](#installation)
2. [Premier lancement](#premier-lancement)
3. [Configuration](#configuration)
4. [Organisation des données](#organisation-des-données)
5. [Utilisation des commandes](#utilisation-des-commandes)
6. [Choix de conception](#choix-de-conception)
7. [Fonctionnalités avancées](#fonctionnalités-avancées)
8. [Développement, tests et qualité](#développement-tests-et-qualité)
9. [Dépannage](#dépannage)

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/). Python 3.12 ou plus récent est nécessaire ;
uv le télécharge automatiquement s'il est absent.

### 1. Installer uv

Linux / macOS :

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell) :

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Rouvrez ensuite le terminal et vérifiez avec `uv --version`.

### 2. Récupérer le projet

```bash
git clone <url-du-depot>
cd velo_ESIA
```

### 3. Installer la commande `velo`

```bash
uv tool install .
```

La commande `velo` est alors utilisable depuis n'importe quel dossier, comme n'importe
quelle commande du terminal. Si le terminal ne la trouve pas, exécutez `uv tool update-shell`
puis rouvrez le terminal.

Pour mettre à jour après une modification du code : `uv tool install --reinstall .`
Pour désinstaller : `uv tool uninstall velo-esia`.

## Premier lancement

```bash
velo init
```

`velo init` est à lancer **une seule fois** après l'installation. Il :

1. crée le fichier de configuration `config.yaml` avec les valeurs par défaut (réseau V'Lille) ;
2. crée le dossier des données collectées ;
3. vérifie la connexion avec V'Lille en téléchargeant les trois fichiers qui changent rarement
   (`system_information`, `station_information`, `vehicle_types`).

```text
$ velo init
Configuration créée : <chemin du config.yaml>
Dossier de données créé : <dossier de données>
Connexion à V'Lille : OK (289 stations)
```

Si la configuration existe déjà, elle n'est pas écrasée (sauf avec `--force`). Si la connexion
échoue, la configuration et les dossiers sont tout de même créés et un avertissement est affiché :
relancez simplement `velo refresh` quand le réseau est de retour.

Ensuite, `velo status` doit afficher l'état du réseau.

## Configuration

Le fichier `config.yaml` est créé par `velo init` (son chemin est affiché à ce moment-là).
Il se modifie à la main et est **validé au démarrage de chaque commande** : une valeur invalide
produit un message d'erreur qui nomme le réglage concerné (par exemple `collect.interval_seconds`).
La variable d'environnement `VELO_CONFIG` permet d'utiliser un autre fichier.

```yaml
network:
  name: V'Lille
  gbfs_url: https://media.ilevia.fr/opendata/gbfs.json
data:
  folder: /home/alice/.local/share/velo
refresh:
  max_age_days: 7          # au-delà : avertissement dans velo status
collect:
  interval_seconds: 120    # minimum 60
alerts:
  low_bikes: 2             # 2 vélos ou moins : presque vide
  low_docks: 2             # 2 places ou moins : presque pleine
dashboard:
  refresh_seconds: 60      # minimum 60
logging:
  level: INFO              # DEBUG, INFO, WARNING, ERROR ou CRITICAL
```

| Réglage | Rôle | Valeur par défaut |
|---|---|---|
| `network.name` | Nom du réseau (sert aussi à nommer son dossier de données) | `V'Lille` |
| `network.gbfs_url` | URL de `gbfs.json`, **seule URL lue dans la configuration** | flux Ilévia |
| `data.folder` | Dossier des données | dossier de données utilisateur de l'OS |
| `refresh.max_age_days` | Âge (en jours) au-delà duquel `velo status` invite à lancer `velo refresh` | `7` |
| `collect.interval_seconds` | Secondes entre deux relevés (minimum 60) | `120` |
| `alerts.low_bikes` | Seuil « vide ou presque vide » | `2` |
| `alerts.low_docks` | Seuil « pleine ou presque pleine » | `2` |
| `dashboard.refresh_seconds` | Secondes entre deux mises à jour du tableau de bord (minimum 60) | `60` |
| `logging.level` | Niveau de détail du journal | `INFO` |

**Ordre de priorité**, identique pour toutes les commandes : l'option donnée à la commande
(par exemple `velo alerts --low-bikes 5`), sinon la valeur de `config.yaml`, sinon la valeur par
défaut définie dans le code.

Dossier de données par défaut : `~/.local/share/velo` sous Linux,
`C:\Users\<nom>\AppData\Local\velo` sous Windows.

## Organisation des données

Un dossier par réseau, contenant les trois fichiers qui changent rarement, les favoris et
l'historique. Le journal `velo.log` est écrit à la racine du dossier de données.

```text
<dossier de données>/
├── velo.log
└── vlille/
    ├── system_information.json
    ├── station_information.json
    ├── vehicle_types.json
    ├── favorites.json
    └── history/
        ├── 2026-11-18.csv
        └── 2026-11-19.csv
```

Les favoris sont enregistrés dans `favorites.json` (et non dans `config.yaml`).

### Format de l'historique

Un fichier CSV par jour (`AAAA-MM-JJ.csv`), une ligne par station et par relevé :

```csv
timestamp,station_id,bikes,docks,is_installed,is_renting,is_returning,last_reported
2026-11-18T08:14:00+01:00,42,3,17,true,true,true,2026-11-18T08:13:41+01:00
```

- `timestamp` : date du relevé (champ `last_updated` du flux), en ISO 8601, **en heure locale
  avec le décalage horaire** ;
- `bikes` / `docks` : vélos disponibles / places libres ;
- `is_installed`, `is_renting`, `is_returning`, `last_reported` : champs du flux de la station.

Un historique collecté par un autre groupe, au même format, est directement exploitable.

## Utilisation des commandes

Toutes les commandes affichent un message clair (jamais une trace d'exception) et se terminent
avec un code de sortie non nul en cas d'erreur (réseau indisponible, identifiant inconnu,
configuration invalide…). Un *avertissement* signale un résultat à interpréter avec prudence
sans empêcher la commande d'aboutir.

| Commande | Rôle |
|---|---|
| `velo init [--force]` | Prépare l'outil (voir [Premier lancement](#premier-lancement)) |
| `velo refresh` | Met à jour les données qui changent rarement |
| `velo status` | Résumé de l'état du réseau en temps réel |
| `velo station search <texte>` / `velo station list` | Chercher ou lister les stations |
| `velo favorites [add <id> \| remove <id>]` | Afficher, ajouter ou retirer des favoris |
| `velo alerts [--low-bikes N] [--low-docks N]` | Stations hors service, vides ou pleines |
| `velo dashboard [--refresh SECONDES]` | Tableau de bord mis à jour en continu |
| `velo collect [...]` | Enregistre l'état du réseau à intervalle régulier |
| `velo history [--from AAAA-MM-JJ] [--to AAAA-MM-JJ]` | Périodes et relevés enregistrés |
| `velo query --metric ... [sélection] [--by G] [--top N]` | Analyse l'historique |

L'aide de chaque commande est disponible avec `velo <commande> --help`.

### `velo refresh`

Retélécharge `system_information`, `station_information` et `vehicle_types`, puis affiche la date
de la mise à jour et le nombre de stations. L'outil n'étant pas conçu pour tourner en permanence,
c'est à vous de lancer cette commande quand `velo status` vous y invite.

### `velo status`

Télécharge l'état actuel du réseau (`station_status`) à chaque lancement et affiche la date de
ses données. Si les fichiers qui changent rarement datent de plus que `refresh.max_age_days`,
un avertissement invite à lancer `velo refresh`.

```text
$ velo status
V'Lille - données du 16/11/2026 à 12:05
Stations    en service 285 / 289    hors service 4
            vides 23    pleines 9
Vélos       disponibles 1284    places libres 2917
            taux de remplissage 31 %
```

### `velo station`

```text
$ velo station search gare
ID       Station
2        Gare Lille Flandres
7        Gare Lille Europe
```

`velo station list` affiche toutes les stations avec leur identifiant. Les identifiants servent
ensuite à `velo favorites` et à `velo query --station`. Les règles de la recherche sont décrites
dans [Choix de conception](#choix-de-conception).

### `velo favorites`

```bash
velo favorites            # état en temps réel des favoris
velo favorites add 42     # ajouter la station 42
velo favorites remove 42  # retirer la station 42
```

- Maximum **10 favoris** : si la liste est pleine, `add` renvoie une erreur et invite à en retirer un.
- `add` renvoie une erreur si l'identifiant n'existe pas ou si la station est déjà en favori ;
  `remove` renvoie une erreur si la station n'y est pas.
- Sans favori, `velo favorites` explique comment en ajouter.

### `velo alerts`

Liste, classées par type, les stations **hors service**, **vides ou presque vides** (nombre de
vélos ≤ `alerts.low_bikes`) et **pleines ou presque pleines** (places libres ≤ `alerts.low_docks`).
Les seuils se remplacent le temps d'une commande :

```bash
velo alerts --low-bikes 5 --low-docks 3
```

Une station hors service n'est pas signalée une seconde fois comme vide ou pleine. S'il n'y a
aucune alerte, la commande l'indique.

### `velo dashboard`

Affiche en temps réel : un en-tête (réseau, date des données, temps restant avant la prochaine
mise à jour), les statistiques globales du réseau, les favoris avec l'évolution de leur nombre de
vélos et de places libres, et les alertes sur toutes les stations.

```bash
velo dashboard                # intervalle de config.yaml (dashboard.refresh_seconds)
velo dashboard --refresh 90   # toutes les 90 secondes (minimum 60)
```

En cas d'erreur réseau, le tableau de bord conserve les dernières données affichées et le
signale. Il se ferme avec **Ctrl+C**. Il réutilise les mêmes fonctions de calcul et d'affichage
que `status`, `favorites` et `alerts`.

### `velo collect`

Enregistre, à intervalle régulier, l'état de toutes les stations. Lancez-la sur les périodes que
vous souhaitez étudier (pensez à avoir lancé `velo init` au préalable).

| Option | Rôle |
|---|---|
| *(aucune)* | La collecte tourne jusqu'à **Ctrl+C** |
| `--interval SECONDES` | Secondes entre deux relevés (défaut : configuration, minimum 60) |
| `--duration DUREE` | Arrêt automatique après une durée : `45s`, `90m`, `3h`, `1h30m`, `2d` |
| `--until "AAAA-MM-JJ HH:MM"` | Arrêt automatique à une date et une heure locales (dans le futur) |
| `--once` | Un seul relevé, puis arrêt |

```bash
velo collect --duration 3h                 # trois heures, un relevé toutes les 120 s
velo collect --interval 300 --until "2026-11-20 22:00"
velo collect --once
```

- Un fichier CSV par jour, nommé d'après la date de chaque relevé : plusieurs collectes le même
  jour écrivent dans le même fichier, et une collecte qui passe minuit continue dans le fichier
  du jour suivant.
- Un relevé dont la date `last_updated` a déjà été enregistrée n'est pas enregistré une seconde
  fois (même entre deux lancements de la commande).
- Une erreur réseau est journalisée et la collecte réessaie à l'intervalle suivant, sans
  s'arrêter. Avec `--once`, l'erreur est en revanche rapportée (code de sortie non nul).
- À la fin, **même après Ctrl+C**, un bilan est affiché : nombre de relevés enregistrés,
  relevés ignorés, erreurs, premier et dernier relevé.

### `velo history`

Affiche les **périodes** enregistrées, numérotées de la plus ancienne à la plus récente, avec
leur début, leur fin, leur durée et leur nombre de relevés. Une période ne correspond pas
forcément à un fichier : un fichier peut contenir plusieurs périodes, et une période peut
s'étendre sur deux fichiers (collecte passant minuit).

```text
$ velo history
Historique V'Lille : 3 périodes, 183 relevés
#    Début                Fin                  Durée        Relevés
1    18/11/2026 07:15     18/11/2026 08:15     1 h 00       31
2    19/11/2026 07:14     19/11/2026 08:14     1 h 00       31
3    21/11/2026 22:00     22/11/2026 02:00     4 h 00       121
```

`--from` et `--to` limitent l'affichage aux relevés de ces jours (les périodes gardent leur
numéro). Sans historique, la commande l'indique et invite à lancer `velo collect`.

### `velo query`

Analyse l'historique enregistré sur une sélection de relevés.

```bash
velo query --metric METRIQUE [METRIQUE ...] [sélection] [--by GROUPE] [--top N]
```

**Sélection des données** (sans option de date ni de période : tout l'historique) :

| Option | Rôle |
|---|---|
| `--date AAAA-MM-JJ` | Un jour |
| `--from`, `--to` | Un intervalle de dates (`AAAA-MM-JJ`) ou de dates et d'heures (`"AAAA-MM-JJ HH:MM"`) |
| `--period N [N ...]` | Une ou plusieurs périodes, par leur numéro dans `velo history` |
| `--days` | `weekdays`, `weekend` ou une liste de jours (`lundi`, `monday`, `1` à `7`…) |
| `--hours 7-9` | Une plage horaire |
| `--station <id>` | Une seule station |

**Métriques** (plusieurs possibles dans une même requête) :

| Métrique | Définition |
|---|---|
| `avg_bikes` | Nombre moyen de vélos disponibles |
| `avg_docks` | Nombre moyen de places libres |
| `empty_rate` | Proportion des relevés où la station est vide (0 vélo), en % |
| `full_rate` | Proportion des relevés où la station est pleine (0 place libre), en % |

`--by` regroupe les résultats par `station`, `hour`, `weekday` ou `day` ; `--top N` n'affiche
que les N premiers résultats.

```text
$ velo query --metric empty_rate --days weekdays --hours 7-9 --by station --top 3
Avertissement : La sélection comporte des interruptions.
Données : périodes 1, 2 - 62 relevés
Groupe                               empty_rate   Relevés
2 Gare Lille Flandres                   100.0 %        62
1 Vauban                                 25.8 %        62
3 Gambetta                                0.0 %        62
```

**Données manquantes** : les résultats ne portent que sur les relevés disponibles, les
interruptions ne sont jamais comblées ni estimées, et le nombre de relevés utilisés est toujours
affiché. Un avertissement signale une sélection qui comporte des interruptions (plusieurs
périodes). S'il n'y a aucune donnée sur la sélection, la commande renvoie une erreur et affiche
les périodes disponibles.

## Choix de conception

### États d'une station

- **Hors service** : une station est hors service dès que l'un des trois indicateurs
  `is_installed`, `is_renting` ou `is_returning` est faux. Une station qui ne permet pas à la fois
  de prendre et de rendre un vélo ne remplit plus son rôle.
- **Vide ou presque vide** : nombre de vélos ≤ `alerts.low_bikes` (par défaut 2).
- **Pleine ou presque pleine** : nombre de places libres ≤ `alerts.low_docks` (par défaut 2).
- Dans `velo status`, *vides* = stations en service avec **0 vélo** et *pleines* = stations en
  service avec **0 place libre** (les seuils ne s'appliquent qu'aux alertes).
- Une station hors service est **exclue** des totaux de vélos et de places, du taux de remplissage,
  des stations vides ou pleines et des requêtes `velo query` : ses vélos ne sont pas réellement
  disponibles.
- **Taux de remplissage** = vélos disponibles ÷ (vélos disponibles + places libres), sur les
  stations en service.
- Une station à la fois sous le seuil de vélos et sous le seuil de places n'est listée qu'une fois
  dans `velo alerts`, comme vide ou presque vide.

### Recherche de stations (`velo station search`)

- Le texte est interprété comme une **expression régulière** (module `re`), ce qui permet par
  exemple `velo station search "gare|vauban"`. Une expression invalide produit une erreur claire.
- La recherche est **partielle** : il suffit que le motif apparaisse n'importe où dans le nom.
- La **casse est ignorée** (`GARE`, `gare` et `Gare` sont équivalents).
- Les **accents ne sont pas neutralisés** : `republique` ne trouve pas `République`.

### Détection des périodes (`velo history`)

Deux relevés consécutifs appartiennent à la même période si leur écart est **strictement inférieur
à trois fois l'intervalle de collecte** (`collect.interval_seconds`, soit 6 minutes par défaut).
Ce seuil tolère un ou deux relevés manquants (erreur réseau passagère, flux pas encore mis à
jour) sans couper la période, mais traite comme une interruption un écart plus long, qui signifie
que la collecte s'est arrêtée.

Le seuil est calculé à partir de la valeur de `config.yaml`, et non de l'option `--interval`
utilisée lors d'une collecte. Si vous collectez avec un autre intervalle, indiquez-le dans la
configuration pour que les périodes soient détectées correctement.

### Sélection et classement de `velo query`

- `--hours 7-9` retient les relevés de **07h00 à 08h59** : l'heure de début est incluse, celle de
  fin exclue. Les heures et les jours sont ceux de l'heure locale enregistrée dans le relevé.
- Dans `--to AAAA-MM-JJ`, le jour indiqué est inclus en entier.
- `--top N` classe les résultats par valeur **décroissante de la première métrique** demandée ;
  sans `--top`, les résultats sont triés par groupe.
- La colonne *Relevés* donne le nombre de relevés distincts utilisés pour chaque groupe.

### Robustesse et journalisation

- Les données reçues de l'API sont validées avant d'être utilisées.
- Une ligne invalide dans un fichier CSV est ignorée avec un avertissement (numéro de ligne et
  fichier indiqués) lors de la lecture de l'historique.
- Les messages de suivi utilisent le module `logging` : seuls les avertissements et erreurs
  s'affichent dans la console ; **tous** les messages à partir du niveau `DEBUG` sont écrits dans
  `velo.log`.
- Les fichiers JSON et les favoris sont écrits de façon atomique (fichier temporaire puis
  remplacement) : un Ctrl+C ne laisse jamais un fichier corrompu.
- Compatibilité Windows et Linux : chemins manipulés avec `pathlib`, fichiers ouverts en
  `encoding="utf-8"` et les CSV avec `newline=""`.

### Architecture

| Module | Rôle |
|---|---|
| `cli.py` | Analyse des arguments (`argparse`) et routage des commandes |
| `commands/` | Une commande par fichier, qui orchestre sans calculer ni mettre en forme |
| `gbfs.py` | Accès au flux GBFS : les URLs des flux sont **découvertes** à partir de `gbfs.json` |
| `models.py` | Objets métier (stations, état des stations, relevés) |
| `analytics.py` | Calculs : états, alertes, statistiques, favoris |
| `display.py` | Affichage avec Rich, séparé des calculs |
| `storage.py` | Chemins, fichiers JSON, favoris, CSV de l'historique |
| `config.py` | Chargement, priorité et validation de `config.yaml` |
| `logging_utils.py` | Configuration de `logging` (console et fichier) |

Aucune URL de flux n'est écrite en dur : seule l'URL de `gbfs.json` est lue dans la
configuration, les autres sont découvertes à partir de lui.

## Fonctionnalités avancées

Aucune fonctionnalité avancée n'est réalisée : le projet couvre le socle commun obligatoire.

## Développement, tests et qualité

```bash
uv sync                  # crée l'environnement virtuel et installe les dépendances
uv run velo status       # lance la commande depuis le dépôt, sans l'installer
uv run pytest            # tests
uvx ruff check           # vérification du code
```

- Les tests utilisent `pytest` sur de petits jeux de données préparés à la main ; les appels à
  l'API sont simulés (aucun accès réseau pendant les tests).
- Le code est vérifié avec `ruff check` et utilise des docstrings et des annotations de type.

## Dépannage

| Message ou symptôme | Solution |
|---|---|
| `velo` : commande introuvable | `uv tool update-shell`, puis rouvrir le terminal |
| `Configuration absente : exécutez 'velo init'` | Lancer `velo init` |
| `... lancez velo refresh` | Les données des stations sont absentes ou anciennes : lancer `velo refresh` |
| `Réseau indisponible` | Vérifier la connexion ; avec `velo collect`, la collecte réessaie seule |
| `Aucune donnée exploitable pour cette sélection` | Élargir la sélection : les périodes disponibles sont affichées |

## Données

Données ouvertes de la Métropole Européenne de Lille et d'Ilévia, publiées gratuitement et sans
inscription au format GBFS : <https://media.ilevia.fr/opendata/gbfs.json>.