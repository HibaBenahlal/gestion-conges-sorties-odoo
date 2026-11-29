from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    insea_employee_id = fields.Many2one("hr.employee", compute="_compute_insea_employee", compute_sudo=True, store=False)
    insea_pending_count = fields.Integer(compute="_compute_insea_pending_count", compute_sudo=True)

    def _compute_insea_employee(self):
        for user in self:
            user.insea_employee_id = user.employee_id[:1]

    @api.depends("employee_id", "employee_id.insea_request_ids.state")
    def _compute_insea_pending_count(self):
        Request = self.env["insea.leave.request"].sudo()
        for user in self:
            employee = user.employee_id[:1]
            if user.with_user(user).has_group("insea_hr_leave_custom.group_insea_hr"):
                domain = [("state", "=", "hr_approval")]
            elif employee:
                domain = [("state", "=", "submitted"), ("manager_id", "=", employee.id)]
            else:
                domain = [("id", "=", 0)]
            user.insea_pending_count = Request.search_count(domain)

    def _insea_is_hr(self):
        return any(user.with_user(user).has_group("insea_hr_leave_custom.group_insea_hr") for user in self)

    def _insea_get_hr_users(self):
        return self.env.ref("insea_hr_leave_custom.group_insea_hr").users
