# PHASE 1 — Analyse et architecture
Mini-projet Systèmes Integrés — INSEA 2026-2027 — Société Lambda

## 1. Reformulation du sujet

Développer un module Odoo `insea_hr_leave_custom` qui dématérialise deux types de demandes RH :

| Volet | Contenu | Valideurs | Solde congés |
|---|---|---|---|
| Autorisation de sortie | Durée en heures, ≤ 4 h par demande, ≤ 3 demandes ET ≤ 8 h cumulées par mois calendaire, motif obligatoire (médical / administratif / urgence personnelle) | Manager N+1 uniquement (validation finale) | Aucun impact |
| Congé payé annuel | Jours ouvrés, solde accru de 1,5 j/mois, préavis 7 j si > 3 j | Manager N+1 puis RH | Déduction automatique |
| Congé exceptionnel (mariage 4 j, naissance 3 j, décès 2 à 3 j) | Justificatif obligatoire (acte d'état civil) | Manager N+1 puis RH | Pas de déduction |
| Congé maladie ordinaire | Justificatif obligatoire (certificat médical) | Manager ; + RH si durée > 1 jour | Pas de déduction |

Contrôles transverses : non-chevauchement (avec demandes soumises/en validation/approuvées du même employé), blocage de la validation finale sans justificatif, motif de refus obligatoire, demande non modifiable après soumission.

## 2. Ambiguïtés identifiées et solutions retenues (à pouvoir défendre en soutenance)

| # | Ambiguïté du sujet | Choix de conception |
|---|---|---|
| A1 | La liste des états contient « Soumis » ET « Approbation N+1 », mais une demande soumise attend justement le manager. | Cinq états stockés : `draft`, `submitted`, `hr_approval`, `approved`, `refused`. L'état `submitted` (libellé « Soumis — Approbation N+1 ») EST l'étape Manager Validation : les contrôles sont exécutés à la soumission, puis la demande attend le manager. `approved` est ajouté comme état final explicite (le sujet parle de « validation finale »). |
| A2 | « 3 autorisations OU 8 heures cumulées » | Les deux plafonds s'appliquent ensemble : la demande est refusée dès que l'un des deux serait dépassé. |
| A3 | Quelles demandes comptent dans le plafond mensuel ? | Les autorisations de l'employé dans le même mois calendaire (date de début) à l'état `submitted` ou `approved` (les brouillons et refus ne comptent pas). Contrôle exécuté à la soumission et re-vérifié à l'approbation. |
| A4 | Mois calendaire pour une sortie | Mois de la date de sortie. Une sortie tient sur un seul jour (date_from = date_to). |
| A5 | « Maladie > 1 jour » nécessite RH | Maladie de durée ≤ 1 jour ouvré : validation finale par le manager. Maladie > 1 jour : manager puis RH. |
| A6 | Décès : « 2 à 3 jours » | Modèle de configuration `insea.family.event` avec `min_days` et `max_days` ; décès = 2 à 3 ; mariage = 4 et naissance = 3 (min = max). La durée demandée doit être comprise dans la fourchette. |
| A7 | Jours ouvrés ou ouvrables | Jours ouvrés, calculés avec le calendrier de travail de l'employé (méthode standard `_get_work_days_data_batch` de hr.employee). |
| A8 | Calcul du solde | Solde = 1,5 × mois complets de travail effectif depuis la date d'entrée (champ `insea_hire_date` ajouté à hr.employee) − jours de congé payé approuvés. Les jours de congé payé en attente (soumis ou en validation RH) sont réservés pour éviter les doubles dépenses. |
| A9 | Justificatif — quand le bloquer ? | Contrôlé à la soumission ET avant toute validation finale (le sujet impose le blocage à la validation finale ; la soumission stricte est une sécurité supplémentaire, signalée comme choix de conception). |
| A10 | Calendrier visible de qui ? | Chacun voit dans le calendrier ce que ses droits permettent (employé : lui-même ; manager : son équipe ; RH : tous). |
| A11 | Lien avec `hr.leave` standard | Le workflow est porté par un nouveau modèle `insea.leave.request` (le workflow standard de `hr.leave` n'a pas les mêmes états). À l'approbation finale d'un congé, un `hr.leave` est créé et lié (`insea_request_id`) afin que l'absence apparaisse dans le module standard Congés. |

## 3. Choix de version et prérequis

**Version retenue : Odoo 17.0 Community (LTS-like stable, très documentée).**
Raisons : syntaxe de vues stable (`<tree>`, expressions directes `invisible="state != 'draft'"` sans `attrs`), API ORM connue (`@api.depends`, `@api.constrains`, `_inherit`, `mail.thread`), installateur Windows disponible, et support de `hr_holidays` complet. Odoo 18 renomme `<tree>` en `<list>` : si votre enseignant impose une autre version, indiquez-la avant la Phase 3.

Prérequis : Python 3.10 ou 3.11 (fourni avec l'installateur Windows Odoo), PostgreSQL 14 ou 15, VS Code, Git. Dépendances Odoo du module : `hr`, `hr_holidays`, `mail`.

## 4. Architecture

Modèles standards étendus (`_inherit`) : `hr.employee`, `hr.leave`, `hr.leave.type`, `res.users`.
Modèles créés (`_name`) : `insea.leave.request`, `insea.leave.justification`, `insea.family.event`, `insea.leave.refuse.wizard` (TransientModel).

Groupes de sécurité : `group_insea_employee` ⊂ `group_insea_manager` ⊂ `group_insea_hr`. L'administrateur système est le groupe standard `base.group_system` (droits complets via le CSV).

## 5. Arborescence finale

```
insea_hr_leave_custom/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   ├── hr_leave_type.py
│   ├── hr_employee.py
│   ├── hr_leave.py
│   ├── res_users.py
│   ├── family_event.py
│   ├── leave_justification.py
│   └── leave_request.py
├── wizard/
│   ├── __init__.py
│   ├── refuse_wizard.py
│   └── refuse_wizard_views.xml
├── security/
│   ├── security.xml            (catégorie + groupes)
│   ├── record_rules.xml
│   └── ir.model.access.csv
├── views/
│   ├── leave_request_views.xml (form, list, search, calendar, graph, pivot, actions)
│   ├── leave_type_views.xml
│   ├── family_event_views.xml
│   ├── hr_employee_views.xml
│   └── menus.xml
├── data/
│   ├── sequence_data.xml
│   ├── leave_type_data.xml
│   ├── family_event_data.xml
│   └── mail_template_data.xml
├── demo/
│   └── demo_data.xml
├── reports/
│   └── leave_request_report.xml (fiche PDF de la demande)
├── static/description/ (icône)
└── tests/
    ├── __init__.py
    ├── common.py
    ├── test_exit_permission.py
    ├── test_leave.py
    ├── test_workflow.py
    └── test_security.py
```

Ordre de chargement du manifeste : security → data → views → wizard → menus → demo.

## 6. Plan des parties suivantes

- Partie 1 (fournie) : analyse + 3 fichiers PlantUML.
- Partie 2 : modèles Python, manifeste, sécurité.
- Partie 3 : vues XML, menus, données, notifications, rapport PDF.
- Partie 4 : tests + démo + guide d'installation PowerShell/Docker.
- Partie 5 : rapport technique et scénario de soutenance.
