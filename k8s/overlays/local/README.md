# Test local SCRUM-30

Cet overlay conserve les workloads, sondes, ConfigMaps, Services, RBAC et PVC
de `k8s/base`. Il remplace seulement les images applicatives par les builds
locaux de `7e9f9de`, retire l'annotation IRSA et exclut SecretStore,
ExternalSecret, Issuer, Certificate et Ingress. Aucun contrôleur AWS,
External Secrets, cert-manager ou Ingress n'est nécessaire. Le stockage
dynamique est fourni par la StorageClass `standard` de kind.

Depuis la racine du dépôt, avec Docker et kind disponibles :

```powershell
kind create cluster --name pfs-scrum30 --wait 180s
docker build -f backend/Dockerfile -t pfs-backend:scrum30-7e9f9de .
docker build -t pfs-frontend:scrum30-7e9f9de frontend
kind load docker-image --name pfs-scrum30 pfs-backend:scrum30-7e9f9de
kind load docker-image --name pfs-scrum30 pfs-frontend:scrum30-7e9f9de
kubectl --context kind-pfs-scrum30 apply -f k8s/base/namespace.yaml
# Le Secret est transmis sur stdin, jamais écrit dans Git ni affiché.
python -c "import json,secrets; print(json.dumps({'apiVersion':'v1','kind':'Secret','metadata':{'name':'pfs-app-secrets','namespace':'pfs'},'type':'Opaque','stringData':{'MONGO_URI':'mongodb://mongodb:27017/','JWT_SECRET':secrets.token_urlsafe(48)}}))" | kubectl --context kind-pfs-scrum30 apply -f -
kubectl --context kind-pfs-scrum30 apply -k k8s/overlays/local
python k8s/tests/test-cluster.py kind-pfs-scrum30
```

Le test écrit un marqueur dans `us17_validation.proof`, recrée uniquement le
Pod MongoDB de ce cluster dédié, puis vérifie que le marqueur a persisté.

MongoDB conserve le comportement US07 sans authentification. JWT_SECRET est
aléatoire et temporaire ; Auth reste le stub existant. Les images locales ne
prouvent pas l'accès au registre ECR. Le test HTTP passe par les Services,
sans qualifier l'Ingress, TLS ni la synchronisation des secrets AWS.
Le cluster et son volume restent disponibles pour inspection ; ne supprimer
`pfs-scrum30` que lorsque ses données de test ne sont plus nécessaires.
