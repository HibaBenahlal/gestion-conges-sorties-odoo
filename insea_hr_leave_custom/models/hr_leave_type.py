from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    insea_category = fields.Selection([
        ("exit_permission", "Autorisation de sortie"),
        ("paid_leave", "Congé payé annuel"),
        ("family_event", "Événement familial"),
        ("sick_leave", "Congé maladie"),
    ], string="Catégorie Lambda", index=True)
    insea_requires_justification = fields.Boolean(string="Justificatif obligatoire")
    insea_requires_hr_approval = fields.Boolean(string="Validation RH après manager", default=True)
    insea_deducts_balance = fields.Boolean(string="Déduit du solde", default=False)

    _sql_constraints = [("insea_category_unique", "UNIQUE(insea_category)", "Chaque catégorie Lambda ne peut être associée qu'à un type de congé.")]

    @api.constrains("insea_category", "request_unit")
    def _check_insea_category(self):
        for leave_type in self:
            if leave_type.insea_category == "exit_permission" and leave_type.request_unit != "hour":
                raise ValidationError(_("Une autorisation de sortie doit être exprimée en heures."))
