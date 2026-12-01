# L’atelier — version serveur

Aucun module biblique. Application HTML5 et serveur Python Flask / SQLite.

## Essai sous Windows avec Docker Desktop
1. Décompresser le ZIP. Ouvrir PowerShell dans le dossier contenant compose.yaml.
2. `Copy-Item .env.example .env` puis `notepad .env`. Remplacer les trois valeurs par des secrets distincts et longs (gestionnaire de mots de passe). Ne jamais publier ce fichier.
3. `docker compose up --build -d`
4. Ouvrir http://localhost:8000. Créer le premier compte avec ADMIN_CODE. Les autres comptes utilisent INVITE_CODE. Le premier inscrit est organisateur.
5. Arrêt : `docker compose down` (ne pas ajouter -v, qui supprimerait les données).

## Publication sur Internet
Choisir un hébergeur de conteneurs Docker avec HTTPS et disque persistant (par exemple Render avec service et disque compatibles). Déposer les fichiers dans un dépôt Git privé, sans .env. Créer un service Docker depuis ce dépôt, configurer SECRET_KEY, ADMIN_CODE, INVITE_CODE, COOKIE_SECURE=1 et DATABASE_PATH=/data/atelier.db dans les variables du service. Monter un disque persistant sur /data. Le serveur utilise PORT fourni par l’hébergeur, ou 8000. Health check : /health. Utiliser l'URL HTTPS fournie. Ne pas utiliser Netlify statique seul : il ne lance pas ce serveur. Les tarifs et écrans des hébergeurs ne sont pas vérifiés ici.

## Exploitation
- Un seul espace collectif. Les comptes ont des mots de passe hachés et des sessions. Les groupes servent au classement : leurs données sont accessibles à tout compte authentifié via l’API, ne pas y stocker d'informations confidentielles.
- Les organisateurs peuvent gérer les événements et rôles. Les participants peuvent répondre aux invitations, voter, écrire dans leurs groupes et cocher leurs tâches. Actualisation périodique hors messagerie ; changer d’écran pour actualiser les messages.
- En cas de modification concurrente, le serveur rejette la seconde sauvegarde : réessayer après actualisation.
- Les rappels sont internes, sans push ni e-mail. Pas de récupération de mot de passe ni de vérification e-mail. Configurer une limitation des tentatives de connexion au niveau du proxy avant ouverture publique. Réserver l’accès à un groupe de confiance et prévoir un audit sécurité pour un usage large.
- Sauvegarder régulièrement la base SQLite avec une sauvegarde cohérente (arrêter le service pendant la copie ou utiliser l’API SQLite backup). L’export JSON depuis les paramètres ne contient pas les comptes de connexion. Les données locales des anciennes versions ne sont pas migrées automatiquement.
