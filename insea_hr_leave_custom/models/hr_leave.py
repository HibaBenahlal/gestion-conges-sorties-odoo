from odoo import fields, models


class HrLeave(models.Model):
    _inherit = "hr.leave"

    insea_request_id = fields.Many2one("insea.leave.request", string="Demande Lambda", readonly=True, copy=False, index=True)

    _sql_constraints = [("insea_request_unique", "UNIQUE(insea_request_id)", "Une demande Lambda ne peut créer qu'un seul congé Odoo.")]
