# Skills Claude — Découpage Studio

Trois skills qui produisent les documents de l'outil, à la mise en page exacte, en parlant simplement à Claude :

| Dossier | Produit |
|---|---|
| `scenario/` | Scénario au modèle KIT (Lorem ipsum) : PDF, images, Word. Entrée : Fountain, Final Draft ou texte dicté. |
| `decoupage/` | Découpage technique : PDF, images, Excel ; modèle vierge (`--blank`). |
| `storyboard/` | Planches de storyboard : PDF, images. |

Découpage et storyboard partagent le même fichier JSON (voir leurs `SKILL.md`). La direction artistique se règle à part (`--da`), sans toucher à la mise en page. Règles détaillées : `docs/regles-mise-en-page.md`.

## Installer
- **Claude (web, Bureau)** : compresser chaque dossier en .zip, puis Paramètres › Fonctionnalités › Skills › Importer.
- **Claude Code** : copier les dossiers dans `~/.claude/skills/` (ou `.claude/skills/` d'un projet).

Dépendances Python : reportlab, openpyxl, Pillow (présentes dans l'environnement de Claude).
