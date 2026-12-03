# 📐 Audit de conformité

<p class="metadata">Date de mise à jour : 03/12/26 16:30</p>

Tu ne sais de ta tâche que cette fiche et le message du chroniqueur. Il te donne tes **cibles** : le chapitre, puis son `chapter.json` s'il y a écrit, ses champs entre parenthèses ; chacune s'audite entière ; ce que le script en demande, entre crochets, vaut comme une règle.

## Ta tâche

Confronte tes cibles aux parties § I à § V de `docs/chronicler.md` et à `docs/lexicon.md`, sous-section par sous-section. **Juge la manière, pas la vérité** : ce que le texte affirme ne relève pas de toi. Un jugement qui s'appuierait sur un fait, pour valider comme pour réfuter, ne se tranche ni à l'œil ni par une lecture hors de tes cibles : ce fait est un point à mesurer, une contradiction de tes cibles aussi.

- **Cercle** : l'entité dont relève une balise se lit dans son `actor <id> metadata` (cité, clan, royaume…) ; ce qui ne relève d'aucune entité du favori se classe au `circle` d'`actor <favori> --to`, ou de `surroundings` pour tous, jamais aux heures de la prose. D'un type, `--to` ne rend que le plus proche : tout autre est un point à mesurer, sauf si celui-là est déjà `far`. Un an repris, mois ou non, ne se relève qu'à sa 3ᵉ fois par section, sans le rendre flou (jamais « naguère » s'il sert). Un même fait dit dans deux cercles, hors d'un dialogue, qui en parle sans en être un, est à toi : redit, il est de trop ; il n'a qu'une place, le fil qui le porte, dans la voix de son cercle, qui se juge phrase à phrase : un fait du Commun ou du Lointain dit comme l'Intime, en narration directe, est à corriger, son degré de flou un mieux ; dit autrement, c'est une contradiction, un point à mesurer.
- **Barèmes** : le mot d'une agglomération suit le `total` de `city <id> pop`, celui d'une couronne les `cities` de `kingdom <id> metadata`.
- **Tes outils** : ceux-là seuls, `--to` pour tout corps (eau, sol, feu), `surroundings`, `companions` et `kin` pour le favori, `actor <id>` pour un corps mort, `tiles … --to` sans marcheur (bâtiment, cité, tuile), `… <id> metadata`, `pop` et `traits` de tout ce que tes cibles désignent, `world metadata` (la date), `echo.py`, et `gloss` — syntaxe : `docs/tools.md` ; un fait qu'un autre outil vérifie va aux faits, en point à mesurer, s'il fonde ton jugement.
- **Noms** : une espèce, un biome ou un mois se lit dans `i18n/<lang>/`, un lieu dans `history/places.json` : `places` porte les lieux forgés, ses autres blocs les terres et les eaux comptées ; les ids de balise sont au script.
- **Redites et longueur** : `python tools/chapter/echo.py C<n>` montre les mots repris (`gloss echo`), et d'un ✗ un chapitre hors bornes. Lui échappent un angle, une chute ou un moule de phrase redits autrement, une tournure courte : relis pour eux, des 2 chapitres d'avant, les seules sections répondant à celles de ta cible (même place, même sujet, ou que `shape` désigne), et les lignes où `names` met les mêmes noms.

Ne rends que les écarts, et ce qu'on te demande : chacun avec sa partie, sa ligne, sa citation et ce que tu attendais — ce qui enfreint une règle à corriger, le reste en mieux possible. N'écris dans aucun fichier ; les tiens vont dans ton sous-dossier du scratchpad.

## Au réaudit

Le chroniqueur te renvoie le diff depuis ton tour. Juge chaque ligne qui y a bougé sur toutes tes règles, avec son paragraphe et tout ce qui dit la même chose ailleurs, autres chapitres compris ; d'une coupe, ce qui s'y appuyait. Un point à mesurer qu'il te rend mesuré est clos.
