# Découpage Studio — mémo de travail

Référence : `SPEC.md` (fait foi, ne jamais modifier). Avancement : `PROGRESS.md` (reprendre d'ici). Arbitrages : `DECISIONS.md`.

## Stack
Vite 5 + React 18 + TypeScript strict · Zustand + immer + zundo · Dexie (IndexedDB) · @dnd-kit · ExcelJS · pdf-lib (+ fontkit) · qrcode-generator · lucide-react · CSS natif (tokens) + CSS Modules · Vitest + Playwright.

## Commandes
- `npm run dev` — serveur de dev
- `npm run test` — tests unitaires (Vitest) ; `npm run test:coverage` pour la couverture de `src/domain`
- `npm run test:e2e` — Playwright headless (build + preview sur :4173, Playwright 1.56.1) ; dans un conteneur dont le Chromium préinstallé diffère : `PW_CHROMIUM=/opt/pw-browsers/chromium npx playwright test --trace off`
- `npm run build` — typecheck + build de production
- `npm run lint`

## Conventions
- Interface en français, identifiants de code en anglais.
- Logique métier = fonctions pures dans `src/domain/`, testées (`*.test.ts` à côté du fichier).
- Numéros de séquence/plan toujours dérivés de l'ordre, jamais stockés.
- Routage par hash (`#/grid`, `#/print`…) pour GitHub Pages.
- Commits en français à l'impératif, un par sous-tâche significative. Jamais de force-push.
- Pas de Tailwind, pas de kit UI, pas d'emoji dans l'interface.

## Préférences de l'utilisateur (durables, prioritaires)
- Répondre en français, style élégant ; ne jamais imiter sa façon d'écrire. Réponses courtes, économes en tokens.
- Aucun artefact, fichier de présentation ou mise en page coûteuse sans son accord : texte simple par défaut, proposer le reste.
- Design : uniquement noir, gris, blanc (pas de bleu ni de couleur d'accent). Une seule police : Inter. Icônes au trait, fines.
- Minimaliste et ergonomique : pas d'astuces, de tutoriels, de textes d'aide ni de toasts inutiles ; pas de doublons dans l'interface (libellés, menus, titres qui se répètent).
- Ne pas appliquer bêtement une demande : penser aux interdépendances (format ↔ minutage ↔ colonnes ↔ modèles ↔ exports), être force de proposition, s'auto-relire et corriger avant de livrer.
- Publier = pousser sur `main` (GitHub Pages). Tester avant (tsc, lint, vitest, e2e concernés). Les tags git ne passent pas (403), c'est accepté.

## Architecture récente (v2.11.0)
- Skills Claude : `skills/` (`scenario-kit`, `decoupage-technique`, `storyboard`) — exports hors application, mêmes règles (`docs/regles-mise-en-page.md`) ; modifier une règle d'export = la modifier dans l'app ET dans la skill, puis relancer leurs tests.
- Coquille : `features/shell` (Topbar + ProjectMenu, Sidebar groupée et réductible, SettingsPage en brouillon, Account pour Google).
- Scénario : `domain/screenplay.ts` (blocs typés ↔ Fountain, « @ » seul = réplique sans personnage), `domain/scriptLayout.ts` (gabarit du modèle KIT : Courier Prime, 58 lignes, pagination ; sert l'éditeur et tous les exports, tests ligne à ligne sur `src/domain/__fixtures__/kit`), `domain/fdx.ts` (Final Draft), `features/scenario/ScriptEditor.tsx` (pages de l'export à l'écran, lignes de 16 px), `scriptExport.ts` (PDF texte pdf-lib, images, .docx). `ScriptReader` reste le lecteur du panneau du découpage.
- Note d'intention : `domain/richText.ts` (HTML réduit et nettoyé), `features/intention/RichEditor.tsx` (pages A4, ruban, barre d'état, annulation propre), `noteExport.ts` ; `intentionHtml` + `intention` (texte brut tenu à jour).
- Minutage du scénario : `domain/chronometry.ts` (pages / caractères / type, réglage `scriptChrono`) ; marques d'emphase et surlignage `[[=couleur]]` dans `scriptLayout.ts`, jamais imprimés.
- Production : `domain/schedule.ts` (jours, bandes, bandeaux, cascade), `domain/registry.ts` (numéros, 1er jour), `domain/locations.ts` (lieux de tournage), `domain/production.ts` + `productionChart.ts` + `features/production` (calendrier de production en Gantt, tournage lié au plan de travail), `features/calendar` (calendrier Jour / Semaine / Mois / Année).
- Carte : `domain/geo.ts` (géocodage Nominatim gardé dans `doc.geocodes`, cadrage de la carte imprimée), `features/map` (Leaflet en gris, `staticMap.ts` pour l'export de la feuille de service).
- Comparaison des versions : `domain/scriptDiff.ts` (séquences, blocs, mots ; seul le texte imprimé), `domain/scriptDiffLayout.ts` (PDF), `features/versions/ComparePage.tsx` (`#/scenario?compare=A~B`, invités : versions publiées seulement).
- Versions du film (V1, V2…) : `domain/versions.ts` (la courante vit dans le doc ; les autres figées dans `doc.versions[].slice` : scénario, séquences, plans, actions ; même identifiants, la préparation est commune), `domain/sceneAlign.ts` (rapprochement des scènes : lieu, texte en triplets, personnages, ordre), `domain/revision.ts` (nouveau texte → découpage suivi), `features/versions` (sélecteur dans Scénario et Découpage, marques de révision). Ne jamais effacer la préparation d'une séquence ou d'un plan qu'une autre version garde (`keptElsewhere` dans ops).
- Relecture : `domain/comments.ts` (commentaires par version, ancres scénario / cellule / séquence), `features/comments` (bulle, fenêtre ouverte depuis le menu des versions, marques de l'aperçu) ; partage en mode « Commenter » (`store/share.ts`, seuls les commentaires passent).
- Dépouillement : `domain/tagging.ts` + `features/breakdown/SceneText.tsx`.
- Numérotation : `domain/numbering.ts` — numéro de séquence = celui de sa scène au scénario (ancre, sinon lieu), bis « 4A » hors scénario, position sans scénario ; type `SeqNo` (nombre ou texte), `compareSeqNo` pour trier.
- Téléphone : `features/grid/mobile/` (PlanScreen, feuilles Valeur / Mouvement / Action / Son / texte, Overview, useRowDrag) ; `domain/phoneCut.ts`, `domain/soundField.ts`.
- Import d'un découpage par une IA : `domain/cutImport.ts` (`applyCut`, `updatePreview`, `cutToMarkdown`) ; réglage `cutImportUpdate` (absent = jamais modifier l'existant).
- Fiches personnages et décors : `features/scenario/CharacterFacts.tsx`, `DecorFacts.tsx`, `OrphanFiches.tsx` dans les panneaux du Scénario (le Registre n'existe plus ; `#/registry` mène au découpage).
- Découpage : `GridPage` porte les vues Tableau / Storyboard et la bascule Aperçu (tableau ou planches) ; `grid/CutExport.tsx` = export unique.
- Plan au sol : pièce et cotes dans `domain/floorplan.ts` (`setRoom`, `roomDimensions`, `ROOM_LIMITS`) ; `domain/floorSymbols.ts` (projecteur, caméra, rails : mêmes tracés écran / export), `features/floorplan/icons.tsx`.
- Assistant : `domain/aiTools.ts` (outils), `features/assistant` (fournisseurs, `askWithImage` pour la vision, raccourcis `quickActions.ts`, conversation, panneau).
- Interview dans le découpage : `domain/interview.ts` (placeSetup, setSetupNumber, syncInterviewShots appelé dans `projectStore.mutate`), plans liés par `Shot.interview`, numéros 3A/3B (`domain/numbering.ts`).
- Rapports du scénario : `domain/scriptReports.ts` ; panneaux `features/scenario/ResearchPanels.tsx` ; page de garde détectée à l'import (`detectTitlePage`).
- Serveur Cloudflare (environnement « decoupage-studio », jeton tenu par le réseau de la session) : `server/relay/worker.js` (relais du partage, `store/relayPeer.ts`) + `accounts.js` (comptes, sauvegarde en ligne ; `cloud.ts` provider `studio`) ; déployer par `npm run deploy:relay`.
- Numérotation figée (option) : `settings.frozenShots`, `frozenShotLabel` dans `domain/numbering.ts`.
- Google Drive : `store/cloud.ts` (dormant sans `VITE_GOOGLE_CLIENT_ID`, variable de dépôt `GOOGLE_CLIENT_ID` lue par deploy.yml).
- Relecture en ligne (Drive) : `domain/reviewSnapshot.ts`, `reviewMerge.ts`, `reviewTrailer.ts`, `store/review.ts`, `store/reviewDrive.ts`, `features/review` (route `review`) ; variables `GOOGLE_CLIENT_ID`, `GOOGLE_API_KEY`, `GOOGLE_APP_ID`.

- Séquencier : `domain/outline.ts` (phrase « = » et note `[[ds:…]]`, `moveEntry`, `insertEntry`, `carryOutline`, intrigues, `sequenceSummary`), `domain/truby.ts`, `domain/outlineLayout.ts`, `ops.applyScenarioEdit` (ancres recalées, `reorderCut`) ; `features/scenario/outline/` (Liste, Par intrigue, Intrigues), `SequencesPanel.tsx`, `outlineExport.ts`. Page Scénario : `#/scenario?view=outline|script|cut|stats`.

## Chantiers en cours (au 6 déc. 2026, v2.11.0) — voir « Reprise » en fin de PROGRESS.md
- Google Drive (synchronisation et relecture en ligne) : code prêt ; l'utilisateur doit créer l'ID client OAuth, la clé d'API restreinte et noter le numéro du projet, puis les mettre dans les variables de dépôt `GOOGLE_CLIENT_ID`, `GOOGLE_API_KEY`, `GOOGLE_APP_ID`. Connexion Google sur un poste partagé : conseiller la navigation privée ; vraie solution proposée = serveur propre (Cloudflare) sans Google.
- Ouvert : numéro de page de l'éditeur au-delà du PDF sur un scénario annoté (notes comptées à l'écran).
- Production, à faire (accordé) : horaire par plan ; « Même lieu que » dans la page des lieux de tournage. Ne pas toucher la page Découpage (jugée parfaite). Refusés : programme par poste, mot de passe oublié, Set.a.light.
- Ouverts (Safari jamais vérifié) : pincement du trackpad dans le dessin, pied de page @page, captures très longues, pont Claude Desktop (contenu mixte) ; en-tête collant de la grille à vérifier.
- Reportés (à proposer) : raccords pour la scripte (page de production à part), mode révision du scénario.
- Cap décidé (30 nov.) : la voix et Claude d'abord, le logiciel pour voir et retoucher. Étape 1 (faite, `skills/`) : des skills Claude qui produisent les exports (scénario PDF/images/Word au modèle KIT ; découpage PDF/Excel ; storyboard PDF/images), à partir de `docs/regles-mise-en-page.md` et des fichiers `docs/reference/lorem/`. Étape 2 : l'outil en artefact piloté par Claude (Chat, Bureau, Code), projets enregistrés sur l'ordinateur (Claude Bureau), lien de partage pour l'affichage. Le connecteur MCP passe après. En attente aussi : correctif du serveur (limites par IP, quota 250 Mo), à déployer sur accord.
- Ne pas changer de modèle en cours de session longue (le cache est perdu) : changer au début d'une session.
- Toujours vérifier les deux thèmes (captures clair et sombre) avant de pousser ; ne jamais pousser si un test échoue (relancer seuls les tests instables : `share`, `review-drive`, `production` sous charge).
