from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class FamilyEvent(models.Model):
    _name = "insea.family.event"
    _description = "Événement familial"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    code = fields.Selection([("marriage", "Mariage"), ("birth", "Naissance"), ("death", "Décès")], required=True)
    min_days = fields.Float(required=True, default=1)
    max_days = fields.Float(required=True, default=1)
    leave_type_id = fields.Many2one("hr.leave.type", string="Type de congé")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("days_range", "CHECK(min_days > 0 AND max_days >= min_days)", "La fourchette de jours est invalide."),
        ("code_unique", "UNIQUE(code)", "Le code de l'événement familial doit être unique."),
    ]

    @api.constrains("min_days", "max_days")
    def _check_days_range(self):
        for event in self:
            if event.min_days <= 0 or event.max_days < event.min_days:
                raise ValidationError(_("La fourchette de jours doit être positive et cohérente."))
