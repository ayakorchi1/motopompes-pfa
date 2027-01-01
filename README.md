# Surveillance des motopompes

Projet de fin d'année : diagnostic de pannes de motopompes à partir des données AI4I 2020 (UCI, CC BY 4.0).

- **Interface :** Streamlit (`streamlit_app.py`, `ecrans/`)
- **Backend :** FastAPI et SQLite (`backend/`)
- **Modèle :** XGBoost, expliqué avec SHAP (`modele/`)
- **Simulateur de capteurs :** `simulateur/`

Les capteurs sont simulés. Le parc de pompes, les équipes et les techniciens sont fictifs. Prototype d'étude, sans lien avec un site réel.

## Mise en ligne
Fichier principal : `streamlit_app.py`. Les mots de passe ne sont pas dans le code. Ils se donnent dans les secrets de Streamlit :

```toml
[mots_de_passe]
responsable = "A CHANGER"
technicien = "A CHANGER"
chef = "A CHANGER"
```

L'historique repart à zéro quand l'application redémarre.
