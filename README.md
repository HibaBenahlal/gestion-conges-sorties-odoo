# INSEA — Gestion des absences Lambda

Module Odoo Community **17.0** pour gérer les autorisations de sortie et les congés de la société fictive Lambda. Le workflow dédié utilise `insea.leave.request`; les congés approuvés sont créés et liés à `hr.leave` afin d'apparaître dans l'application standard Time Off.

## Fonctionnalités

- Autorisations de sortie de 4 heures maximum, avec plafonds cumulés de 3 demandes et 8 heures par mois.
- Congés annuels acquis à raison de 1,5 jour par mois complet, avec réservation du solde par les demandes soumises ou en validation RH.
- Congés familiaux configurables (mariage 4 jours, naissance 3 jours, décès 2 à 3 jours) et maladies avec justificatif obligatoire.
- Calcul des jours travaillés depuis le calendrier de l'employé et les jours fériés globaux.
- Circuit : brouillon → soumis (attente manager) → validation RH si requise → approuvé, ou refusé avec motif obligatoire.
- Calendrier, historique et notifications dans le fil de discussion Odoo.

## Démarrage Docker

À la racine du projet :

```powershell
Copy-Item odoo.conf.example odoo.conf
# Remplacer la valeur de admin_passwd dans odoo.conf avant de démarrer.
docker compose up -d
```

Ouvrir [http://localhost:8069](http://localhost:8069), créer la base, puis installer `INSEA - Gestion des absences Lambda` depuis Applications. L'image configurée est Odoo 17.0 avec PostgreSQL 16. Pour l'installation locale et le scénario de démonstration, consulter [docs/guide_installation.md](docs/guide_installation.md).

## Structure

- `insea_hr_leave_custom/` : module Odoo, sécurité, modèles, vues et données de démonstration.
- `docs/rapport_technique.md` : architecture, choix métier et limites.
- `00_analyse_architectureSI.md` : analyse d'architecture du dossier.
- `odoo.conf.example` : configuration Docker sans mot de passe administrateur réel.

La conception détaillée est décrite dans l'analyse d'architecture. Le champ de date d'entrée employé doit être renseigné pour calculer le solde annuel. Le calendrier de travail et ses jours fériés globaux doivent aussi être configurés dans Odoo.
