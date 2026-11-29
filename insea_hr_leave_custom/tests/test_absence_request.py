import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLambdaAbsenceRequest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        manager_group = cls.env.ref("insea_hr_leave_custom.group_insea_manager")
        cls.manager_user = cls.env["res.users"].create({
            "name": "Manager Lambda", "login": "test_manager_lambda",
            "groups_id": [(6, 0, [manager_group.id])],
        })
        cls.manager = cls.env["hr.employee"].create({"name": "Manager Lambda", "user_id": cls.manager_user.id})
        cls.employee = cls.env["hr.employee"].create({
            "name": "Employé Lambda", "parent_id": cls.manager.id,
            "insea_hire_date": cls.today - timedelta(days=400),
        })
        cls.types = cls.env["hr.leave.type"]
        cls.exit_type = cls.types.search([("insea_category", "=", "exit_permission")], limit=1)
        cls.annual_type = cls.types.search([("insea_category", "=", "paid_leave")], limit=1)
        cls.sick_type = cls.types.search([("insea_category", "=", "sick_leave")], limit=1)
        cls.family_type = cls.types.search([("insea_category", "=", "family_event")], limit=1)

    def _request(self, category="exit", start=None, end=None, **vals):
        leave_type = {"exit": self.exit_type, "annual": self.annual_type, "sick": self.sick_type, "family": self.family_type}[category]
        start = start or self.today + timedelta(days=20)
        end = end or start
        data = {
            "employee_id": self.employee.id, "leave_type_id": leave_type.id,
            "date_from": start, "date_to": end,
            "description": "Motif de test suffisamment explicite",
            "hour_from": 9.0, "hour_to": 11.0,
        }
        if category == "exit":
            data["exit_reason"] = "administrative"
        data.update(vals)
        if category == "family" and "family_event" in data:
            code = data.pop("family_event")
            data["family_event_id"] = self.env["insea.family.event"].search([("code", "=", code)], limit=1).id
        attachment = data.pop("attachment", None)
        filename = data.pop("attachment_filename", "justificatif.pdf")
        if attachment:
            data["justification_ids"] = [(0, 0, {"name": "Justificatif de test", "file_name": filename, "file": attachment})]
        return self.env["insea.leave.request"].create(data)

    def _submit(self, request):
        request.submit_request()
        return request

    def test_01_two_hour_exit_is_accepted(self):
        request = self._request()
        self.assertEqual(request.duration_hours, 2.0)
        self._submit(request)
        self.assertEqual(request.state, "submitted")

    def test_02_five_hour_exit_is_rejected(self):
        with self.assertRaises(ValidationError):
            self._request(hour_to=14.0)

    def test_03_fourth_exit_in_calendar_month_is_rejected(self):
        first = (self.today.replace(day=1) + timedelta(days=32)).replace(day=1) + timedelta(days=10)
        for offset in (0, 2, 4):
            self._submit(self._request(start=first + timedelta(days=offset)))
        with self.assertRaises(ValidationError):
            self._submit(self._request(start=first + timedelta(days=6)))

    def test_04_monthly_eight_hour_limit_is_enforced(self):
        first = (self.today.replace(day=1) + timedelta(days=32)).replace(day=1) + timedelta(days=10)
        for offset in (0, 2):
            self._submit(self._request(start=first + timedelta(days=offset), hour_to=13.0))
        with self.assertRaises(ValidationError):
            self._submit(self._request(start=first + timedelta(days=4), hour_to=12.0))

    def test_05_medical_exit_requires_attachment(self):
        request = self._request(exit_reason="medical")
        with self.assertRaises(ValidationError):
            self._submit(request)

    def test_06_annual_leave_with_sufficient_balance(self):
        start = self.today + timedelta(days=20)
        request = self._request("annual", start, start + timedelta(days=1))
        self.assertGreaterEqual(self.employee.insea_leave_balance, request.duration_days)
        self._submit(request)

    def test_07_annual_leave_insufficient_balance_is_rejected(self):
        self.employee.insea_hire_date = self.today - timedelta(days=10)
        start = self.today + timedelta(days=20)
        request = self._request("annual", start, start + timedelta(days=8))
        with self.assertRaises(ValidationError):
            self._submit(request)

    def test_08_long_annual_leave_requires_seven_days_notice(self):
        start = self.today + timedelta(days=3)
        with self.assertRaises(ValidationError):
            self._submit(self._request("annual", start, start + timedelta(days=5)))

    def test_09_overlapping_active_request_is_rejected(self):
        start = self.today + timedelta(days=15)
        self._submit(self._request(start=start))
        with self.assertRaises(ValidationError):
            self._submit(self._request("sick", start, start))

    def test_10_required_document_blocks_final_approval(self):
        start = self.today + timedelta(days=20)
        request = self._request("sick", start, start + timedelta(days=1), attachment=False)
        from odoo.addons.insea_hr_leave_custom.models.absence_request import _WORKFLOW_TOKEN
        request.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write({"state": "hr_approval"})
        with self.assertRaises(ValidationError):
            request.hr_approve()

    def test_11_manager_finally_approves_exit(self):
        request = self._request()
        self._submit(request)
        request.manager_approve()
        self.assertEqual(request.state, "approved")

    def test_12_paid_leave_uses_manager_then_hr(self):
        start = self.today + timedelta(days=20)
        request = self._request("annual", start, start + timedelta(days=1))
        self._submit(request)
        request.manager_approve()
        self.assertEqual(request.state, "hr_approval")
        request.hr_approve()
        self.assertEqual(request.state, "approved")

    def test_13_refusal_requires_reason(self):
        request = self._request()
        self._submit(request)
        with self.assertRaises(ValidationError):
            request._apply_refusal(" ")
        request._apply_refusal("Effectif minimum requis")
        self.assertEqual(request.state, "refused")

    def test_14_employee_cannot_read_other_employees_requests(self):
        User = self.env["res.users"]
        Groups = self.env.ref
        manager_user = User.create({"name": "Manager sécurité", "login": "lambda_manager_access", "groups_id": [(6, 0, [Groups("insea_hr_leave_custom.group_insea_manager").id])]})
        employee_user = User.create({"name": "Employé sécurité", "login": "lambda_employee_access", "groups_id": [(6, 0, [Groups("insea_hr_leave_custom.group_insea_employee").id])]})
        other_user = User.create({"name": "Autre sécurité", "login": "lambda_other_access", "groups_id": [(6, 0, [Groups("insea_hr_leave_custom.group_insea_employee").id])]})
        manager = self.env["hr.employee"].create({"name": "Manager sécurité", "user_id": manager_user.id})
        employee = self.env["hr.employee"].create({"name": "Employé sécurité", "user_id": employee_user.id, "parent_id": manager.id})
        other = self.env["hr.employee"].create({"name": "Autre sécurité", "user_id": other_user.id})
        def make_for(person):
            return self.env["insea.leave.request"].create({
                "employee_id": person.id, "leave_type_id": self.exit_type.id,
                "date_from": self.today + timedelta(days=20), "date_to": self.today + timedelta(days=20),
                "hour_from": 9.0, "hour_to": 10.0, "exit_reason": "administrative",
                "description": "Demande de test d'accès",
            })
        own_request = make_for(employee)
        other_request = make_for(other)
        Request = self.env["insea.leave.request"]
        self.assertEqual(Request.with_user(employee_user).search([]).ids, own_request.ids)
        self.assertEqual(Request.with_user(manager_user).search([]).ids, own_request.ids)
        hr_group = Groups("insea_hr_leave_custom.group_insea_hr")
        hr_user = User.create({"name": "RH sécurité", "login": "lambda_hr_access", "groups_id": [(6, 0, [hr_group.id])]})
        self.assertEqual(set(Request.with_user(hr_user).search([]).ids), {own_request.id, other_request.id})

    def test_15_marriage_leave_accepts_four_workdays_with_pdf(self):
        start = self.today + timedelta(days=20)
        while start.weekday() != 0:
            start += timedelta(days=1)
        pdf = base64.b64encode(b"%PDF-1.4\nLambda test document\n%%EOF")
        request = self._request(
            "family", start, start + timedelta(days=3), family_event="marriage",
            attachment=pdf, attachment_filename="acte.pdf",
        )
        self.assertEqual(request.duration_days, 4.0)
        self._submit(request)
        self.assertEqual(request.state, "submitted")
