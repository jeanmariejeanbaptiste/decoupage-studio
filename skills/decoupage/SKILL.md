---
name: decoupage-technique
description: Produit le découpage technique d'un film (liste de plans, shot list) en PDF A4 paysage, en images PNG et en classeur Excel, avec la mise en page exacte de Découpage Studio (colonnes, cellules fusionnées, ligne d'espacement entre séquences, pagination). À utiliser dès qu'on parle de « découpage technique », de « liste de plans », de « shot list », de plans à numéroter, ou qu'on demande l'export PDF ou Excel d'un découpage, ou un modèle vierge de découpage à imprimer.
---

# Découpage technique

Claude construit le découpage avec l'utilisateur (séquences, plans, actions), l'écrit en JSON, puis
lance `scripts/decoupage.py`. Les règles techniques (colonnes, largeurs, fusions, marges, tailles,
pagination) sont fixes et identiques à l'application ; seule la direction artistique se règle.

Dépendances : Python 3, `reportlab`, `openpyxl`, `Pillow`. Police Inter fournie dans `fonts/`
(OFL), en graisses 400 / 500 / 600 / 700 / 700 italique.

## Commandes

```bash
S=skills/decoupage/scripts        # chemin du skill
python3 $S/decoupage.py projet.json --pdf decoupage.pdf --xlsx decoupage.xlsx
python3 $S/decoupage.py projet.json --png 'decoupage-{n}.png' --dpi 150     # une image par page
python3 $S/decoupage.py projet.json --pdf d.pdf --da da.json                # direction artistique
python3 $S/decoupage.py projet.json --pdf d.pdf --paper A3 --no-footer
python3 $S/decoupage.py --blank --pdf modele.pdf --xlsx modele.xlsx --pages 3   # modèle vierge
```

Modèle vierge : en-tête de colonnes puis lignes vides jusqu'en bas de chaque page, sans numéro ni
ligne d'espacement (« infini sans gap ») ; `--rows` lignes dans Excel (500 par défaut), `--row-mm`
hauteur de ligne, `--columns sequence,number,subject,…` pour choisir les colonnes.

Toujours regarder une page rendue (`--png`) avant de livrer.

## Format d'entrée (commun avec le skill `storyboard`)

```json
{
  "project": {
    "title": "RAV3", "version": "V3", "date": "2026-12-02",
    "format": "16:9",
    "shotCodeFormat": "3.4",
    "labelStyle": "court",
    "tcMode": "piste", "tcGranularity": "action",
    "frozenNumbering": false,
    "footer": true, "paper": "A4", "perSheet": 4
  },
  "columns": ["sequence", "number", "subject", "value", "angle", "movement", "focal", "action", "tc"],
  "sequences": [
    {
      "label": "Chambre admiratrice",
      "number": 1,
      "shots": [
        {
          "subject": "Admiratrice", "value": "Taille",
          "angle": ["Face", "Hauteur regard"], "movement": ["Tilt haut", "trav avant"],
          "focal": 16, "actionId": "a1",
          "action": "Admiratrice assise sur le lit, pensive", "tc": "0:00 - 0:35",
          "images": ["images/1-1.jpg"]
        },
        { "subject": "Admiratrice", "value": "Rapproché", "angle": "3/4 Face, Hauteur regard",
          "movement": "Trav circulaire", "focal": 16, "actionId": "a1" }
      ]
    }
  ]
}
```

Exemple complet : `examples/rav3.json` (le projet de démonstration de l'application).

### `project`
| Clé | Valeurs | Rôle |
|---|---|---|
| `title`, `version`, `date` | texte ; date `AAAA-MM-JJ` (écrite « 2 décembre 2026 ») | pied de page, titre Excel |
| `format` | `"16:9"`, `"2.39:1"`, `"4:3"`, `"9:16"`… | format d'image (storyboard) |
| `shotCodeFormat` | `"3.4"` · `"3-4"` · `"3D"` | code complet du plan (storyboard) |
| `labelStyle` | `"court"` (Taille) · `"long"` (Plan taille) | libellé des valeurs de cadre |
| `tcMode` | `"piste"` · `"cumulatif"` · `"duree"` | minutage (voir plus bas) |
| `tcGranularity` | `"action"` · `"sequence"` | en cumulatif : TC par action ou par séquence |
| `frozenNumbering` | booléen | numérotation figée : voir « Numéros » |
| `neverMerge` | liste de colonnes | colonnes jamais fusionnées (SÉQUENCE l'est toujours) |
| `noMerge` | booléen | export sans aucune fusion |
| `wordsPerSecond` | `{"action": 2, "dialogue": 2.5, "min": 2}` | durée estimée d'une action |
| `trackDuration` | `"3:01"` | mode piste : durée de la piste (pour « TOUT ») |
| `footer`, `paper` | `true` / `"A4"`, `"A3"` | pied de page, papier |

### `columns` (facultatif)
Par défaut : `sequence, number, subject, value, angle, movement, focal, action, tc`. Facultatives :
`aperture` (Ouverture, rangée après Focale), `dialogue`, `sound` (Son), `notes` (Image),
`status` (Statut), `shootingDay` (Jour). SÉQUENCE et N° sont toujours présentes ; TC MIN reste
toujours la dernière. Les largeurs sont recalculées en proportion.

### Séquence
`label` (écrit en majuscules : « 3, JARDIN SQY »), `number` facultatif : un nombre, ou un numéro bis
`"4A"` ; sans numéro, la séquence suit la précédente (1, 2, 3… ; après « 4A » vient 5).
`duration` : durée forcée de la séquence (cumulatif par séquence).

### Plan
| Clé | Exemple | Notes |
|---|---|---|
| `subject` | `"Candice"` | |
| `value` | `"Taille"`, `"PRP"`, `"Gros plan"` | abréviations reconnues en style long |
| `angle` | `["3/4 Face", "Hauteur regard"]` ou `"3/4 Face, Hauteur regard"` | rangé axe puis hauteur |
| `movement` | `["Trav avant", "Pano"]` ou `"Trav circulaire + suivi"` | vide → « Fixe » à l'export ; « + » conservé |
| `focal` | `50`, `"24-70"`, `{"from": 24, "to": 70}` | « 50mm », « 24 → 70mm » (zoom) |
| `aperture` | `2.8` | « f/2,8 » |
| `action` | texte | porté par le premier plan du bloc |
| `actionId` | `"a1"` | **les plans consécutifs de même `actionId` partagent une seule cellule Action** ; sans `actionId`, chaque plan a sa propre action |
| `dialogue` | texte | colonne Dialogue, par bloc d'action |
| `tc` | `"0:20 - 0:36"`, `"TOUT"` | mode piste : plage du bloc d'action |
| `duration` | `12`, `"0:12"` | mode durée : durée du plan |
| `actionDuration` | `"0:10"` | cumulatif : durée imposée du bloc |
| `sound`, `notes`, `status`, `day` | | colonnes facultatives (`day: 2` → « J2 ») |
| `number` | `3` | numérotation figée seulement |
| `mergeBreak` | `["angle"]` | coupe la fusion avant ce plan pour ces colonnes |
| `images` | `["images/3-1.jpg"]` | storyboard (chemins relatifs au JSON) |

### Vocabulaire de l'application
- Valeurs, du plus large au plus serré : Général (PG), Ensemble (PE), Moyen (PM), Italien (PI),
  Américain (PA), Taille (PT), Rapproché (PRP), Gros plan (GP), Très GP (TGP), Insert (INS).
- Axes : Face, 3/4 Face (gauche/droit), Profil (gauche/droit), 3/4 Dos (gauche/droit), Dos.
  Hauteurs : Hauteur regard, Plongée, Contre-plongée, Top shot, Low angle. Un axe et une hauteur au plus.
- Mouvements : Fixe, Trav avant, Trav arrière, Trav latéral (gauche/droit), Trav circulaire,
  Trav vertical, Boom up/down, Trav courbe, Pano (droite/gauche), Tilt (up/down), Roll,
  Zoom avant/arrière, Suivi, Épaule, Steadicam, Gimbal, Drone, Grue. Plusieurs : « , » ou « + ».

### Numéros (dérivés, jamais saisis)
N° = position dans la séquence (1, 2, 3…). Code complet : `3.4`, `3-4` ou `3D` (lettre : 1 → A,
27 → AA). Numérotation figée (`frozenNumbering: true`) : les plans gardent leur `number` ; un plan
ajouté sans numéro prend le numéro bis du précédent (`2A`, `2B`), « 0A » avant le premier.

### Minutage (colonne TC MIN)
- `piste` (clip) : chaque bloc d'action porte sa plage (`tc`) ; fusion des valeurs identiques.
- `cumulatif` : durée de chaque action = `actionDuration`, sinon mots ÷ 2 /s (dialogue ÷ 2,5 /s),
  2 s au moins ; plages cumulées sur tout le film. Granularité `action` : une plage par bloc
  (fusion par bloc) ; `sequence` : une plage par séquence (une seule cellule).
- `duree` : durée de chaque plan (`duration`, sinon sa part de l'action) ; jamais fusionnée.

## Règles fixes (ne pas modifier)
- A4 paysage (A3 en option), marges 12 mm sur les côtés, 9 mm en haut et en bas, réserve de 12 mm
  en bas de page comme l'impression de l'application, pied de page de 10 mm : « titre · version ·
  date · page x / y », 8 pt, centré.
- Titre « DÉCOUPAGE TECHNIQUE » en page 1 seulement, 8 pt, capitales espacées (0,12 em), 2,5 mm au-dessus du tableau.
- Largeurs : SÉQUENCE 16, N° 2,5, Sujet 8, Valeur 7, Angle 14,5, Mouvement 14, Focale 7,5,
  Action 23,5, TC 7 (Ouverture 5, Dialogue 16, Son 11, Statut 6, Image 12, Jour 4).
- Filets pleins de 1 px, texte centré dans les deux sens ; corps 8,5 pt, interligne 1,2, marges
  internes 1,6 × 1,2 mm ; en-tête 9 pt demi-gras, marges 1,8 × 1 mm, fond gris clair, intitulé
  rétréci (jamais coupé dans un mot) s'il ne tient pas. Graisses : 600 (séquence, N°, sujet,
  son…), 400 (valeur, angle, mouvement, action), 700 (focale, ouverture), 700 italique (TC).
- Fusions verticales par colonne, jamais à travers deux séquences ; comparaison sans casse ni
  espaces superflus ; Action fusionne par bloc (`actionId`), pas par texte ; N° jamais fusionné.
- Ligne d'espacement de 4,2 mm après chaque séquence, la dernière comprise.
- Pagination : une séquence qui tient sur une page n'est jamais coupée ; sinon elle continue
  page suivante, coupée de préférence là où aucune fusion de plus de 30 caractères ne la
  traverse ; l'en-tête est répété ; une cellule fusionnée coupée reprend son texte en haut de page.
- Excel : ligne 1 titre « Découpage technique — titre · version » (26 pt gras), ligne 2 intitulés
  (10 pt gras, répétés à l'impression, volet figé), corps 9 pt gras, mêmes fusions, largeurs en
  proportion de 190 caractères, ligne d'espacement de 12 pt, pied « titre · version / page x / y »,
  mise à l'échelle sur la largeur, onglet « Registre » (séquences, nombre de plans).

## Direction artistique (`--da da.json`)
Ne touche jamais la mise en page. Toutes les clés sont facultatives :
```json
{
  "title": "Découpage technique",
  "titleSize": 8,
  "fonts": { "regular": "polices/Mono-Regular.ttf", "semibold": "…", "bold": "…", "bolditalic": "…", "medium": "…" },
  "colors": { "background": "#ffffff", "ink": "#111111", "title": "#111111", "border": "#1a1a1a",
              "headerBackground": "#f2f2f2", "spacerBackground": "#f2f2f2", "footer": "#000000",
              "columns": { "tc": "#555555" } },
  "inkSaver": false,
  "excelFont": "Inter"
}
```
- `fonts.all` remplace toutes les graisses. Un fichier `.ttf` (chemin relatif au fichier DA), ou une
  police standard PDF (`Helvetica`, `Times-Roman`, `Courier`) ; les PNG utilisent alors Inter.
- `title: ""` supprime le titre. `inkSaver: true` : sans fonds, trait de 2 px sous l'en-tête,
  ligne d'espacement de 2,5 mm sans fond.
- Défaut : sobre, noir, gris, blanc. Rester dans cette gamme sauf demande explicite.

## Fichiers
- `scripts/decoupage.py` : rendu PDF / PNG / XLSX et modèle vierge.
- `scripts/cut_model.py` : lecture du JSON, textes des cellules, numéros, minutage, fusions,
  pagination (port de `src/domain`).
- `scripts/render.py` : dessin en millimètres vers PDF (reportlab) ou PNG (Pillow).
- `scripts/test_merges.py` : tests (`python3 scripts/test_merges.py`), dont la comparaison
  cellule à cellule avec la sortie de l'application sur RAV3 (`scripts/rav3_expected.json`).
- `examples/` : `rav3.json` et ses rendus.
