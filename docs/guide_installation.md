# Guide d'installation et de démonstration

## 1. Prérequis

Le projet cible **Odoo Community 17.0**. La configuration Docker utilise Odoo 17.0 et PostgreSQL 16. Sous Windows, démarrer Docker Desktop avec le moteur Linux, puis ouvrir PowerShell dans le dossier du projet. Une installation depuis les sources requiert Python 3.10 ou 3.11 et PostgreSQL pris en charge par Odoo 17.

## 2. Démarrer avec Docker

```powershell
Copy-Item odoo.conf.example odoo.conf
# Remplacer la valeur de admin_passwd dans odoo.conf avant de démarrer.
docker compose up -d
docker compose ps
```

Ouvrir `http://localhost:8069`, créer la base de données et activer le mode développeur. Dans **Applications**, mettre à jour la liste puis installer **INSEA - Gestion des absences Lambda**. Pour mettre à jour le module après modification :

```powershell
docker compose exec web odoo -c /etc/odoo/odoo.conf -d lambda_db -u insea_hr_leave_custom --stop-after-init
docker compose up -d web
```

## 3. Préparer les employés et rôles

Créer les fiches employés, définir leur manager hiérarchique dans `Manager`, renseigner `Date d'entrée (calcul du solde)` et associer un utilisateur à chacun. Attribuer les groupes **Employé - Demandes Lambda**, **Manager - Validation N+1 Lambda** ou **Responsable RH - Gestion Lambda** depuis les droits d'accès utilisateur. Le manager doit être lié à un utilisateur pour prendre une décision sur les demandes de son équipe.

Le solde annuel est calculé à 1,5 jour par mois complet depuis la date d'entrée, moins les congés annuels approuvés et les demandes annuelles soumises ou en validation RH. Les jours de congé sont calculés à partir du calendrier de travail de l'employé et des jours fériés globaux configurés dans Odoo.

## 4. Configurer et utiliser

Quatre types Lambda sont créés à l'installation. Les événements familiaux sont configurables depuis **Absences Lambda > Configuration > Événements familiaux** : mariage 4 jours, naissance 3 jours et décès de 2 à 3 jours. Les justificatifs acceptés sont les PDF et images PNG/JPG/JPEG/WEBP.

Le workflow comporte cinq états : **Brouillon**, **Soumis** (en attente du manager), **Validation RH**, **Approuvé** et **Refusé**. Une sortie ou une maladie de 1 jour ouvré au plus peut être approuvée par le manager; les congés annuels, familiaux et les maladies de plus d'un jour passent aussi par les RH. Chaque refus exige un motif. À l'approbation finale d'un congé, le module crée le `hr.leave` associé, visible dans Time Off.

Scénario conseillé : soumettre une sortie administrative, la faire approuver par le manager, tester une sortie médicale sans justificatif, créer un congé annuel nécessitant validation RH, puis refuser une demande avec motif. Vérifier le solde et le calendrier des absences.

## 5. Tests

Le module contient des tests Odoo dans `insea_hr_leave_custom/tests/`. Ils sont fournis pour être exécutés dans un environnement Odoo 17 configuré; aucun résultat d'exécution n'est présumé dans ce guide.
