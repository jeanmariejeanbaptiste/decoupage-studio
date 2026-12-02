---
name: scenario-kit
description: Écrire, mettre en page et exporter un scénario au modèle KIT Scenarist « Lorem ipsum » de Découpage Studio (A4, Courier Prime 12 pt, 58 lignes par page) en PDF, images PNG et Word (.docx). À utiliser dès qu'on parle de scénario à mettre en forme, de « PDF du scénario », de Fountain, de Final Draft (.fdx), de page de garde, de séquences numérotées ou d'un texte dicté à transformer en scénario.
---

# Scénario au modèle KIT

Produit les mêmes pages que l'export de Découpage Studio : PDF texte, une image PNG par page (240 ppp), document Word aux styles nommés. La mise en page est figée ; aucune direction artistique à ajouter.

## Entrée
Un fichier Fountain (`.fountain`) ou Final Draft (`.fdx`). Un texte libre ou dicté se convertit d'abord en Fountain :

- **En-tête de séquence** : ligne précédée d'une ligne vide, commençant par `INT.`, `EXT.`, `INT./EXT.` ou `I/E` : `INT. CUISINE - JOUR`. Autre libellé : le forcer par un point (`.FLASHBACK`). Ne pas numéroter : les numéros sont dérivés de l'ordre (un `#1#` final est ignoré).
- **Action** : paragraphe simple, séparé par une ligne vide. Forcer par `!` une ligne en capitales qui n'est pas un personnage.
- **Personnage** : nom en MAJUSCULES seul sur sa ligne, précédé d'une ligne vide, la réplique juste dessous sans ligne vide. Extensions permises : `LÉA (V.O.)`. Forcer par `@` (`@McLEOD`). `@` seul : réplique sans personnage.
- **Didascalie de jeu** : `(en souriant)` sur sa ligne, entre le personnage et la réplique ou au milieu de celle-ci.
- **Transition** : en capitales, finissant par `TO:` ou `FONDU AU NOIR`, `FONDU ENCHAÎNÉ`, `COUPE FRANCHE`, `CUT TO`, entourée de lignes vides ; sinon la forcer par `>`.
- **Centré** : `> FIN <`. **Saut de page** : `===`.
- **Emphase** : `*italique*`, `**gras**`, `_souligné_`. Non imprimés : `[[note]]`, `/* … */`, `# partie`, `= résumé`.
- **Page de garde** : en tête du fichier, sans ligne vide, puis une ligne vide :
  ```
  Title: Le titre
  Credit: Écrit par
  Author: Prénom Nom
  Source: D'après…
  Contact: adresse@exemple.fr
      06 00 00 00 00
  Draft date: 2 décembre 2026
  ```
  Clés françaises acceptées : `Titre`, `Auteur`, `Date`. Une ligne en retrait prolonge la valeur.

Conserver le texte de l'auteur mot pour mot ; ne pas inventer de scènes, de noms ni de didascalies.

## Exécution
Dépendances : `pip install reportlab pillow` (Python 3.9+). Polices fournies dans `fonts/`.

```
python scripts/scenario.py scenario.fountain --pdf scenario.pdf --png pages/ --docx scenario.docx
```
Autres options : `--lines releve.txt` (relevé des lignes imprimées), `--fountain source.fountain` (Fountain lu, utile depuis un `.fdx`), `--title`, `--author` (métadonnées), `-` pour lire l'entrée standard.

Contrôle : `python scripts/test_fixtures.py` compare la mise en page aux relevés du modèle (`src/domain/__fixtures__/kit/`).

## Sorties
- PDF A4, texte sélectionnable, Courier Prime intégrée ; page de garde non numérotée, puis numéro « 2. » en haut à droite à partir de la deuxième page du texte.
- `pages/page-001.png`… : 1984 × 2806 px, mêmes positions que le PDF.
- `.docx` : styles Séquence, Action, Personnage, Didascalie, Réplique, Transition, Centré ; police intégrée. Word recalcule la pagination : elle peut s'écarter légèrement du PDF, qui fait foi.

## Règles à ne pas enfreindre
- Ne jamais retoucher la géométrie, la police, l'interligne ni les colonnes : le minutage « 1 page ≈ 1 minute » en dépend.
- Pas de couleur, d'en-tête, de logo ni de pied de page ajoutés.
- Numéros de séquence toujours dérivés de l'ordre, jamais écrits à la main.
- Pour vérifier une mise en page, lire le relevé `--lines` ou ouvrir une image, plutôt que de supposer.
