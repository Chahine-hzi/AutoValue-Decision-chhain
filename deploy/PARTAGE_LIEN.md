# Partager le dashboard avec un autre ordinateur

## Option A — Même réseau Wi-Fi

1. Double-cliquer sur `start_dashboard_network.bat`.
2. Repérer la ligne **Network URL** dans la console.
3. Ouvrir cette adresse sur l'autre ordinateur.
4. Autoriser Python dans le pare-feu Windows si Windows le demande.

Le PC qui exécute AutoValue doit rester allumé.

## Option B — Lien public temporaire

1. Installer Cloudflare Tunnel :

```powershell
winget install --id Cloudflare.cloudflared
```

2. Double-cliquer sur `start_dashboard_public.bat`.
3. Copier l'adresse `https://...trycloudflare.com` affichée.
4. Garder les deux fenêtres ouvertes.

Définir `AUTOVALUE_APP_PASSWORD` dans `.env` ou dans les variables d'environnement avant de partager des données privées.

## Option C — Lien permanent

Déployer le dossier **cloud** sur GitHub puis Streamlit Community Cloud. Le fichier `data/cloud/autovalue_cloud.db` est prévu pour cette utilisation. Voir `DEPLOIEMENT_STREAMLIT_CLOUD.md`.
