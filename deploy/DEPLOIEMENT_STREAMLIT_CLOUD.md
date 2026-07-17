# Déploiement permanent sur Streamlit Community Cloud

## Préparer le dépôt

Le dépôt doit contenir au minimum :

- `app.py`
- `autovalue/`
- `requirements.txt`
- `.streamlit/config.toml`
- `data/cloud/autovalue_cloud.db`

Le dashboard sélectionne automatiquement la base cloud lorsque la base complète n'est pas présente. Il est aussi possible de définir :

```text
AUTOVALUE_DB_PATH=data/cloud/autovalue_cloud.db
```

## Déployer

1. Créer un dépôt GitHub privé ou public.
2. Envoyer le contenu du package cloud.
3. Se connecter à Streamlit Community Cloud.
4. Choisir le dépôt, la branche et `app.py`.
5. Dans **Secrets**, ajouter si nécessaire :

```toml
AUTOVALUE_APP_PASSWORD = "un-mot-de-passe-solide"
PILOTERR_API_KEY = "..."
```

6. Déployer.

## Mise à jour des données

La base SQLite hébergée dans le dépôt est en lecture seule de fait pour les mises à jour durables. Pour actualiser les données :

1. exécuter localement le pipeline réel ;
2. lancer `python prepare_cloud_snapshot.py` ;
3. remplacer `data/cloud/autovalue_cloud.db` dans GitHub ;
4. Streamlit redéploiera automatiquement.

Pour une application multi-utilisateur à grande échelle, migrer ensuite vers PostgreSQL.
