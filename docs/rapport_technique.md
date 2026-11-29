# Rapport technique — Gestion des absences Lambda

## 1. Objectif

Le module `insea_hr_leave_custom` dématérialise les demandes de sortie et de congés de la société Lambda. Il fournit les contrôles métier, les justificatifs, le circuit manager/RH, le suivi du solde annuel et la consultation des absences dans Odoo Community 17.0.

## 2. Architecture et workflow

Le modèle `insea.leave.request` porte les règles du projet, tandis que les modèles standards `hr.employee`, `hr.leave.type`, `res.users` et `hr.leave` sont réutilisés. Les modèles personnalisés comprennent aussi les justificatifs `insea.leave.justification`, la configuration `insea.family.event` et l'assistant temporaire de refus. Les fichiers `01_use_caseSI.puml`, `02_class_diagramSI.puml` et `03_state_machineSI.puml` font foi pour les cas d'utilisation, les classes et le cycle de vie.

Les cinq états sont `draft`, `submitted`, `hr_approval`, `approved` et `refused`. `submitted` signifie que la demande a été contrôlée à la soumission et attend la décision du manager. Une sortie ou maladie d'un jour ouvré au plus peut être approuvée à cette étape; les congés payés, familiaux et maladies de plus d'un jour passent ensuite en validation RH. Les décisions conservent la date et l'utilisateur approbateur; un refus conserve son niveau, son auteur et son motif. L'employé ne peut plus modifier ou supprimer sa demande après soumission.

## 3. Règles métier

- Une sortie dure au plus quatre heures, tient sur une journée et respecte les plafonds combinés de trois demandes et huit heures par mois calendaire.
- Un congé annuel acquiert 1,5 jour par mois de service complet. Les jours approuvés sont consommés et les demandes soumises ou en attente RH réservent le solde.
- Un congé de plus de trois jours exige sept jours calendaires de préavis.
- Mariage, naissance et décès sont configurés avec une durée minimale et maximale. Valeurs initiales : 4, 3 et 2–3 jours ouvrés.
- Les jours ouvrés sont calculés par le calendrier de l'employé et retranchent les jours fériés globaux. Les absences personnelles ne sont pas déduites du calcul de durée.
- Les demandes actives qui chevauchent une autre demande du même employé sont refusées, sauf deux sorties le même jour avec des heures distinctes.
- Les types de congé portent les indicateurs `insea_requires_justification`, `insea_requires_hr_approval` et `insea_deducts_balance`; les catégories sont `exit_permission`, `paid_leave`, `family_event` et `sick_leave`.

À l'approbation finale d'un congé, un enregistrement `hr.leave` lié par `insea_request_id` est créé et validé pour intégrer le congé à Time Off. Les autorisations de sortie ne créent pas de `hr.leave`.

## 4. Sécurité et interface

Les groupes sont hiérarchisés : employé, manager, RH. Les ACL définissent les opérations permises sur les modèles; les règles d'enregistrement limitent les demandes et justificatifs visibles aux demandes propres, à l'équipe directe ou à l'ensemble des demandes pour les RH. Les transitions sont opérées par des méthodes contrôlant le rôle, l'état et le lien hiérarchique. Le modèle `res.users` expose le nombre de demandes en attente pour le manager ou les RH.

Les vues XML fournissent formulaires, listes, recherche, calendrier et graphiques. Les messages et abonnements utilisent le fil de discussion Odoo. Les types et événements familiaux sont configurables par l'administrateur.

## 5. Limites et vérification

Le solde expose séparément les jours acquis, consommés, réservés et disponibles. Il reste une règle Lambda indépendante des allocations natives Odoo; le `hr.leave` final sert à faire apparaître les absences dans Time Off. Le projet ne définit pas de politique marocaine de jours fériés : celle-ci dépend du calendrier configuré dans la base. Le champ `insea_hire_date` doit être renseigné sur chaque employé concerné.

Le dépôt comprend des tests automatisés Odoo; leur résultat doit être relevé dans un environnement Odoo 17 fonctionnel. Les vérifications statiques ne remplacent pas une installation et une exécution réelle dans Odoo.
