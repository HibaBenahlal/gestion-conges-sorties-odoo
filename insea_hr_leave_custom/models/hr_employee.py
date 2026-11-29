from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    insea_hire_date = fields.Date(string="Date d'entrée (calcul du solde)", groups="hr.group_hr_user")
    insea_request_ids = fields.One2many("insea.leave.request", "employee_id", string="Demandes Lambda")
    insea_accrued_days = fields.Float(compute="_compute_insea_balance", compute_sudo=True, digits=(16, 2), groups="hr.group_hr_user")
    insea_taken_days = fields.Float(compute="_compute_insea_balance", compute_sudo=True, digits=(16, 2), groups="hr.group_hr_user")
    insea_reserved_days = fields.Float(compute="_compute_insea_balance", compute_sudo=True, digits=(16, 2), groups="hr.group_hr_user")
    insea_leave_balance = fields.Float(compute="_compute_insea_balance", compute_sudo=True, digits=(16, 2), groups="hr.group_hr_user")

    @api.depends("insea_hire_date", "insea_request_ids.state", "insea_request_ids.duration_days", "insea_request_ids.leave_type_id.insea_deducts_balance")
    def _compute_insea_balance(self):
        today = fields.Date.context_today(self)
        for employee in self:
            accrued, taken, reserved = employee._insea_get_balance_parts(today)
            employee.insea_accrued_days = accrued
            employee.insea_taken_days = taken
            employee.insea_reserved_days = reserved
            employee.insea_leave_balance = max(0.0, accrued - taken - reserved)

    def _insea_get_balance_parts(self, at_date):
        self.ensure_one()
        hire_date = self.insea_hire_date
        accrued = 0.0
        if hire_date and hire_date <= at_date:
            months = (at_date.year - hire_date.year) * 12 + at_date.month - hire_date.month
            if at_date.day < hire_date.day:
                months -= 1
            accrued = max(months, 0) * 1.5
        balance_requests = self.insea_request_ids.filtered(
            lambda request: request.leave_type_id.insea_deducts_balance
        )
        taken = sum(balance_requests.filtered(lambda request: request.state == "approved").mapped("duration_days"))
        reserved = sum(balance_requests.filtered(lambda request: request.state in ("submitted", "hr_approval")).mapped("duration_days"))
        return accrued, taken, reserved

    def _insea_get_balance_at(self, at_date):
        self.ensure_one()
        accrued, taken, reserved = self._insea_get_balance_parts(at_date)
        return max(0.0, accrued - taken - reserved)
