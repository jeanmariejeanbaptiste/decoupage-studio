---
name: storyboard
description: Produit les planches de storyboard d'un film en PDF et en images PNG (A4), avec la mise en page exacte de Découpage Studio - une case par plan, image au format du projet, code du plan, légende technique (sujet, valeur, angle, mouvement, focale, action, durée). À utiliser quand on parle de storyboard, de planches, de vignettes par plan, ou qu'on veut imprimer les images d'un découpage technique ; les cases sans image restent blanches, à dessiner.
---

# Storyboard (planches)

Même JSON que le skill `decoupage-technique` : Claude le construit avec l'utilisateur, ajoute les
images de chaque plan (`images`), puis lance `scripts/storyboard.py`.

Dépendances : Python 3, `reportlab`, `Pillow`. Police Inter fournie dans `fonts/` (OFL).

## Commandes

```bash
S=skills/storyboard/scripts
python3 $S/storyboard.py projet.json --pdf planches.pdf --png 'planche-{n}.png'
python3 $S/storyboard.py projet.json --pdf p.pdf --per-sheet 9 --orientation landscape
python3 $S/storyboard.py projet.json --pdf p.pdf --sequences 2,4A --da da.json
python3 $S/storyboard.py projet.json --choices      # cases par feuille possibles pour ce format
```

Un nombre de cases qui remplit mal la feuille pour le format d'image est refusé : le script prend
le choix valable le plus proche (à égalité, le plus grand) et le signale. En 16:9 : 1, 4 ou 9 en
paysage ; 2 ou 6 en portrait. Toujours regarder une planche rendue avant de livrer.

## Format d'entrée

Identique à celui du skill `decoupage-technique` (voir son SKILL.md pour le détail des clés) :

```json
{
  "project": { "title": "RAV3", "version": "V3", "date": "2026-12-02", "format": "16:9",
               "shotCodeFormat": "3.4", "labelStyle": "court", "tcMode": "piste",
               "perSheet": 4, "orientation": "landscape", "footer": true },
  "sequences": [
    { "label": "Chambre admiratrice", "shots": [
      { "subject": "Admiratrice", "value": "Taille", "angle": ["Face", "Hauteur regard"],
        "movement": ["Tilt haut", "trav avant"], "focal": 16, "actionId": "a1",
        "action": "Admiratrice assise sur le lit, pensive", "tc": "0:00 - 0:35",
        "images": ["images/1-1.jpg"] },
      { "subject": "Affiche", "value": "Insert", "angle": "Plongée", "movement": "Tilt bas",
        "focal": 16, "action": "Regarde l'affiche", "images": ["images/1-5a.jpg", "images/1-5b.jpg"] }
    ] }
  ]
}
```

Clés utiles ici : `format` (`"16:9"`, `"2.39:1"`, `"4:3"`, `"9:16"`…), `shotCodeFormat` (`"3.4"`,
`"3-4"`, `"3D"`), `perSheet` (1, 2, 3, 4, 6, 9), `orientation` (paysage par défaut, portrait pour
une image verticale), `frozenNumbering` (+ `number` par plan : numéros bis 2A, 2B), `images`
(chemins relatifs au JSON ; JPEG, PNG…, recadrés au format comme `object-fit: cover`). La durée
de la légende est celle du plan : sa durée en mode `duree`, sinon sa part de l'action.

Exemple : `examples/rav3.json` (images de démonstration dans `examples/images/`).

## Règles fixes (storyboardSheet.ts, StoryboardPage.module.css)
- Feuille A4, marges 10 mm sur les côtés et 6 mm en haut et en bas, bande de pied de page de
  3,5 mm réservée même vide (titre · version · date), 5 mm entre les cases.
- Grille : pour chaque nombre de colonnes qui divise le nombre de cases, la plus grande image au
  format qui tient dans la case (case = image + légende 13 mm + 4,2 mm de cadre + 0,6 mm de
  bordure) ; on garde la plus grande image. Validée si elle occupe au moins 73 % de la hauteur
  utile (ou 80 % de la largeur quand c'est la hauteur qui limite) ; sinon les deux mieux remplies.
- Reste de hauteur : 30 % entre les rangées, puis un quart en haut et le solde en bas ; une seule
  rangée : 40 % en haut, 60 % en bas. Reste de largeur partagé à gauche et à droite.
- Carte : filet de 1 px gris (#999), coins arrondis de 3 px ; image en pleine largeur, filet sous
  l'image ; code du plan en haut à gauche, 8 pt demi-gras, à 4 px du bord, sur une pastille blanche.
- Légende : 7,5 pt, interligne 1,3, justifiée, 3 lignes au plus (le surplus est coupé, « … »),
  marges 1,2 × 2,2 mm ; dans l'ordre : **sujet** · valeur · angle · mouvement · focale · action · durée.
- Plusieurs images pour un plan : côte à côte dans la même carte (elle occupe autant de colonnes),
  séparées par un filet vertical. Une case ne se coupe jamais ; la suite passe à la feuille suivante.
- Sans image : case blanche bordée, prête à dessiner.

## Direction artistique (`--da da.json`)
```json
{
  "fonts": { "regular": "…ttf", "semibold": "…ttf" },
  "colors": { "background": "#ffffff", "card": "#ffffff", "rule": "#999999", "ink": "#111111",
              "code": "#111111", "codeBackground": "#ffffff", "empty": "#ffffff", "footer": "#555555" },
  "radius": true,
  "footer": true
}
```
Ne change ni la grille, ni les tailles, ni l'ordre de la légende. Défaut sobre : noir, gris, blanc.

## Fichiers
- `scripts/storyboard.py` : grille, pagination des cases, rendu PDF / PNG.
- `scripts/cut_model.py`, `scripts/render.py` : identiques à ceux du skill `decoupage-technique`.
