# SCRUM-45 / SCRUM-46 — images et validation locale

## État vérifié le 10 décembre 2026

Branche : `feature/SCRUM-45-fiabiliser-pipeline`. Arbre propre au début de
l'intervention, HEAD local `8cfcef8` (bilan documentaire SCRUM-45 conservé).
Après fetch, develop reste à `210c722` : aucun nouveau commit à intégrer.
La PR [#31](https://github.com/laamri/grc-devsecops-pfs/pull/31) est ouverte,
en brouillon, vers develop, avec HEAD distant `2b8f5ad`.

Le [run push 48427015910](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48427015910)
et le [run PR 48627284819](https://github.com/laamri/grc-devsecops-pfs/actions/runs/48627284819)
échouent au gate des images, sans échec des autres contrôles exécutés. Les logs
du run PR confirment `Docker image security gate failed`. ECR est skipped.

Le diagnostic détaillé et l'inventaire initial sont dans
[le bilan SCRUM-45](scrum45-pipeline.md) et
[le CSV des 134 occurrences](evidence/scrum45/48427015910/vulnerabilities.csv).
Les versions corrigées indiquées, versions installées, statuts et chemins sont
conservés dans ce CSV. Sur le backend, 72 occurrences n'avaient aucune
FixedVersion indiquée pour Bookworm ; aucune dans le frontend.

Exemples de correctifs indiqués : jaraco.context >= 6.1.0, wheel >= 0.46.2,
BusyBox 1.37.0-r32, OpenSSL 3.5.10-r0, cross-spawn 7.1.1/6.0.8,
tar 8.0.2, pacote 21.5.1 et sigstore 4.1.1. Ces versions sont celles des
rapports initiaux, pas des instructions pour remplacer arbitrairement une
dépendance transitive par une version majeure incompatible.

## Corrections de production

- Backend : base officielle Python 3.11.18 sur Alpine 3.25, figée par digest,
  en remplacement de Debian Bookworm. Une migration Trixie seule aurait encore
  laissé des findings sans correctif indiqué ; elle n'est pas retenue.
- Le builder Python utilise des outils figés par versions et empreintes PyPI
  dans `backend/toolchain.lock`, admis explicitement par `.dockerignore`.
  Les dépendances applicatives et leurs hashes restent ceux du lock existant.
- Le venv applicatif est créé sans pip, puis rempli par le pip du builder.
  Le runtime supprime réellement pip, setuptools, wheel, packaging et ensurepip
  de l'installation globale. Les installateurs ne servent pas aux API ; leur
  code n'est plus accessible dans le système de fichiers du conteneur lancé.
  Les tests confirment leur absence via `importlib.util.find_spec`.
- Frontend : base de construction Node 22.24.0 / Alpine 3.25 figée par digest,
  avec npm 12.2.3. Le runtime part d'Alpine 3.25 figé par digest, installe
  libstdc++ via apk (avec ses métadonnées), puis copie le binaire Node officiel
  et la sortie standalone Next.js. npm et Yarn n'entrent dans aucune couche
  publiée de ce runtime ; leurs dépendances tar/cross-spawn/etc. non utilisées
  par l'application ne sont donc plus présentes en production.
- Aucun code, package.json, lockfile applicatif, port, commande de lancement,
  healthcheck ou manifeste de déploiement modifié. Les UID restent 10001 pour
  le backend et 1000 pour le frontend. MongoDB et ses volumes ne changent pas.

Il s'agit d'une suppression des outils inutiles en production, pas d'une
suppression des seules métadonnées. Les paquets applicatifs Python/Next.js,
leurs métadonnées et la base apk restent présents et analysés par Trivy.
Les images de construction/test ne sont pas publiées et ne sont pas couvertes
par l'affirmation « zéro finding » concernant les deux runtimes.

Les références officielles ont été résolues avec `docker pull` et
`docker buildx imagetools inspect` ; les hashes des outils Python viennent
des métadonnées de wheels PyPI et sont contrôlés pendant le build.

## Scans avant / après

Les deux images finales ont été reconstruites localement pour linux/amd64.
Trivy **0.70.0**, comme le run initial, utilise sa base mise à jour localement.
Les commandes du gate conservent `--scanners vuln --severity HIGH,CRITICAL
--exit-code 1`, sans `--ignore-unfixed` ni exclusion. Elles retournent toutes
deux **0**. Des scans complémentaires sans filtre de sévérité ne trouvent
également aucune vulnérabilité.

| Runtime | HIGH avant | CRITICAL avant | CVE uniques avant | Findings après, toutes sévérités |
|---|---:|---:|---:|---:|
| Backend | 90 | 2 | 33 | 0 |
| Frontend | 41 | 1 | 37 | 0 |

Les 134 occurrences initiales correspondaient à 70 CVE distinctes. Aucun
finding UNKNOWN, LOW, MEDIUM, HIGH ou CRITICAL n'est présent dans les rapports
finaux. Aucune vulnérabilité sans correctif ne bloque le gate de ces runtimes.
Cette comparaison porte sur deux instantanés et des distributions différentes ;
elle ne garantit pas l'absence de vulnérabilités futures ou non détectées.

Preuves versionnées :

- [Rapport backend toutes sévérités](evidence/scrum46/backend-trivy.json).
- [Rapport frontend toutes sévérités](evidence/scrum46/frontend-trivy.json).
- [Résumé avant/après](evidence/scrum46/summary.json), IDs des images, empreintes
  des rapports et sources testées (normalisées LF).
- [Résultats et limites des validations](evidence/scrum46/validation.json).

Les rapports du gate et journaux locaux sont disponibles dans
`%TEMP%/scrum46-validation`. Trivy 0.70.0 avertit qu'Alpine 3.25 ne figure pas
dans sa liste EOL : l'analyse des paquets s'exécute, mais l'information de
support de cette version d'OS reste une limite de cet outil. Aucune option
ne masque cet avertissement. Les avertissements de licences et dépréciations
ne sont pas assimilés à une analyse complète de conformité ou de support.

## Validation et limites locales

- Backend : builds runtime et builder réussis ; flake8 ciblé et les deux tests
  pytest réussis dans un conteneur jetable utilisant le même venv applicatif
  verrouillé, avec outils de test ajoutés uniquement à ce conteneur builder.
  Avertissement Starlette/httpx non bloquant.
- Frontend : npm ci, ESLint, TypeScript, build Next.js et préparation des
  manifests sans clés de build réussis. Le runtime charge Node et Next.js,
  fonctionne en non-root et ne contient ni npm ni Yarn.
- Six tests des workflows et trois tests du packaging/runtime Next réussis.
  actionlint 1.7.12 valide CI et DAST. Contrat Kubernetes et rendu kustomize
  réussis.
- Terraform : init sans backend avec lock readonly, fmt, validate et **16 tests
  simulés** réussis dans une copie temporaire. Aucun appel AWS.
- Semgrep : mêmes configurations et gate ERROR que la CI, 107 règles sur
  177 fichiers, zéro finding. Limites existantes conservées : un fichier de
  plus de 1 Mo et douze fichiers ignorés par les patterns existants.
- Trivy filesystem : mêmes filtres HIGH/CRITICAL et ignore-unfixed que la CI,
  code de sortie 0. Cela ne remplace pas les scans images, qui n'ignorent pas
  les vulnérabilités sans correctif.
- Test Compose : frontend, Auth, Task et MongoDB healthy ; proxy HTTP, erreurs
  404/405/422, création de tâches, navigateur réel, rechargement et persistance
  après down/up réussis. Le script retourne néanmoins **1** sur sa vérification
  finale de stabilité des conteneurs préexistants : le service étranger au dépôt
  `secdevops-pharmacy-service-1` redémarre en boucle (exit 1, OOMKilled=false,
  politique unless-stopped). Les événements Docker montrent ces redémarrages
  indépendants ; son compteur de redémarrages continue d'augmenter hors test.
  Ce service n'a pas été modifié ni arrêté par cette intervention. Tous les
  conteneurs, réseaux et volumes jetables de nos tests ont été nettoyés.
  Le test Compose complet n'est donc **pas déclaré réussi**.

SCRUM-45 adapte `scripts/validate_images.py` à l'absence volontaire de pip dans
le runtime : les outils de tests sont installés dans le builder jetable.
Le bloc de tests backend ainsi adapté a été exécuté ; le script complet US06
n'a pas été relancé (il réutilise des tags locaux préexistants).
`scripts/validate_compose.py` compare désormais les champs du cycle de vie
plutôt que les journaux/timestamps de healthchecks, qui évoluent normalement.
Il continue à refuser une suppression ou un vrai redémarrage préexistant,
comme l'échec explicite ci-dessus le montre. Ce contrôle n'est pas désactivé.

## Après le push manuel

```powershell
git push origin feature/SCRUM-45-fiabiliser-pipeline
gh run list --repo laamri/grc-devsecops-pfs --branch feature/SCRUM-45-fiabiliser-pipeline --commit (git rev-parse HEAD) --limit 10
gh pr checks 31 --repo laamri/grc-devsecops-pfs
gh run view <RUN_ID> --repo laamri/grc-devsecops-pfs
gh run view <RUN_ID> --repo laamri/grc-devsecops-pfs --log-failed
```

Vérifier les runs push et PR du nouveau SHA : tous les contrôles, les deux
builds et scans, le gate images et l'archive des preuves doivent réussir.
Télécharger les rapports Trivy et vérifier qu'ils ne sont pas seulement
marqués success par continue-on-error. Vérifier aussi l'archive centralisée,
ses checksums et `metadata/job-results.json`. Les scans, seuils, caches,
dépendances entre jobs et droits des workflows restent inchangés.

**Aucun nouveau run GitHub réussi n'est encore démontré : aucun push effectué.**
ECR doit rester skipped sur cette branche/PR et demeure **non validé** en réel.
Le DAST réseau demeure **non validé**, à exécuter séparément sur une cible de
test explicitement autorisée. Aucune PR créée ou modifiée, aucun merge,
aucune publication ECR et aucune ressource AWS créée.
