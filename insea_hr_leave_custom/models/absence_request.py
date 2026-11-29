import base64
from datetime import datetime, time, timedelta
import pytz

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

_WORKFLOW_TOKEN = object()


class AbsenceRequest(models.Model):
    _name = "insea.leave.request"
    _description = "Demande d'absence Lambda"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(default="Nouveau", readonly=True, copy=False, tracking=True)
    employee_id = fields.Many2one("hr.employee", required=True, default=lambda self: self.env.user.employee_id, index=True, tracking=True)
    user_id = fields.Many2one(related="employee_id.user_id", store=True, readonly=True)
    manager_id = fields.Many2one("hr.employee", related="employee_id.parent_id", store=True, readonly=True)
    department_id = fields.Many2one(related="employee_id.department_id", store=True, readonly=True)
    company_id = fields.Many2one(related="employee_id.company_id", store=True, readonly=True)
    leave_type_id = fields.Many2one("hr.leave.type", required=True, domain="[('insea_category', '!=', False)]", tracking=True)
    category = fields.Selection(related="leave_type_id.insea_category", store=True, readonly=True)
    reason_type = fields.Selection([("medical", "Médical"), ("administrative", "Administratif"), ("personal", "Urgence personnelle")])
    reason_note = fields.Text(tracking=True)
    description = fields.Text(related="reason_note", readonly=False)
    date_from = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    date_to = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    hour_from = fields.Float(string="Heure de début", help="Heure décimale, par exemple 9.5 pour 09 h 30.")
    hour_to = fields.Float(string="Heure de fin")
    duration_hours = fields.Float(compute="_compute_duration", store=True, digits=(16, 2))
    duration_days = fields.Float(compute="_compute_duration", store=True, digits=(16, 2))
    exit_reason = fields.Selection(related="reason_type", readonly=False)
    family_event_id = fields.Many2one("insea.family.event", string="Événement familial")
    justification_ids = fields.One2many("insea.leave.justification", "request_id", string="Pièces justificatives")
    hr_leave_id = fields.Many2one("hr.leave", string="Congé Odoo associé", readonly=True, copy=False)
    refuse_reason = fields.Text(string="Motif du refus", tracking=True, copy=False)
    refusal_reason = fields.Text(related="refuse_reason", readonly=True)
    submit_date = fields.Datetime(readonly=True, copy=False)
    manager_approver_id = fields.Many2one("res.users", readonly=True, copy=False)
    manager_approval_date = fields.Datetime(readonly=True, copy=False)
    hr_approver_id = fields.Many2one("res.users", readonly=True, copy=False)
    hr_approval_date = fields.Datetime(readonly=True, copy=False)
    refused_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    refused_level = fields.Selection([("manager", "Manager"), ("hr", "RH")], readonly=True, copy=False)
    state = fields.Selection([
        ("draft", "Brouillon"), ("submitted", "Soumis"),
        ("hr_approval", "Validation RH"),
        ("approved", "Approuvé"), ("refused", "Refusé"),
    ], default="draft", required=True, tracking=True, index=True)
    requires_justification = fields.Boolean(compute="_compute_request_requirements", store=True)
    requires_hr_approval = fields.Boolean(compute="_compute_request_requirements", store=True)
    justification_count = fields.Integer(compute="_compute_justification_count")
    employee_balance = fields.Float(compute="_compute_employee_balance", compute_sudo=True)
    can_current_user_approve = fields.Boolean(compute="_compute_can_current_user_approve")

    _sql_constraints = [("date_order", "CHECK(date_to >= date_from)", "La date de fin doit être après la date de début.")]

    @api.depends("date_from", "date_to", "hour_from", "hour_to", "category")
    def _compute_duration(self):
        for rec in self:
            if rec.category == "exit_permission":
                rec.duration_hours = max(0.0, rec.hour_to - rec.hour_from) if rec.hour_to >= rec.hour_from else 0.0
                rec.duration_days = 0.0
            else:
                rec.duration_hours = 0.0
                if rec.date_from and rec.date_to and rec.date_to >= rec.date_from:
                    rec.duration_days = rec._get_working_days()
                else:
                    rec.duration_days = 0.0

    @api.depends("category", "reason_type", "leave_type_id.insea_requires_justification", "leave_type_id.insea_requires_hr_approval", "duration_days")
    def _compute_request_requirements(self):
        for rec in self:
            rec.requires_justification = bool(rec.leave_type_id.insea_requires_justification or (rec.category == "exit_permission" and rec.reason_type == "medical"))
            rec.requires_hr_approval = bool(rec.category != "exit_permission" and (rec.duration_days > 1 or rec.leave_type_id.insea_requires_hr_approval))

    @api.depends("justification_ids")
    def _compute_justification_count(self):
        for rec in self:
            rec.justification_count = len(rec.justification_ids)

    @api.depends("employee_id.insea_leave_balance")
    def _compute_employee_balance(self):
        for rec in self:
            rec.employee_balance = rec.employee_id.insea_leave_balance

    @api.depends_context("uid")
    @api.depends("state", "manager_id.user_id")
    def _compute_can_current_user_approve(self):
        for rec in self:
            is_manager = rec.state == "submitted" and rec.manager_id.user_id == self.env.user
            is_hr = rec.state == "hr_approval" and self.env.user.has_group("insea_hr_leave_custom.group_insea_hr")
            rec.can_current_user_approve = bool(is_manager or is_hr)

    def _get_working_days(self):
        self.ensure_one()
        calendar = self.employee_id.resource_calendar_id
        if not calendar:
            return 0.0
        tz = pytz.timezone(calendar.tz or "UTC")
        start = tz.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        end = tz.localize(datetime.combine(self.date_to + timedelta(days=1), time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        data = calendar.get_work_duration_data(start, end, compute_leaves=True, domain=[("resource_id", "=", False)])
        return data.get("days", 0.0)

    @api.constrains("date_from", "date_to", "hour_from", "hour_to", "category", "reason_type", "family_event_id", "duration_days")
    def _check_fields(self):
        for rec in self:
            if rec.date_to < rec.date_from:
                raise ValidationError(_("La date de fin doit être égale ou postérieure à la date de début."))
            if rec.category != "exit_permission" and rec.duration_days < 1:
                raise ValidationError(_("La période doit comprendre au moins un jour ouvré."))
            if rec.category == "exit_permission":
                if not rec.exit_reason:
                    raise ValidationError(_("Le motif de l'autorisation de sortie est obligatoire."))
                if rec.hour_from < 0 or rec.hour_to > 24 or rec.hour_to <= rec.hour_from or rec.duration_hours > 4:
                    raise ValidationError(_("Une autorisation doit durer plus de 0 et au plus 4 heures."))
                if rec.date_from != rec.date_to:
                    raise ValidationError(_("Une autorisation de sortie doit tenir sur une seule journée."))
            elif rec.category == "family_event":
                if not rec.family_event_id:
                    raise ValidationError(_("Précisez l'événement familial."))
                if rec.family_event_id.leave_type_id and rec.family_event_id.leave_type_id != rec.leave_type_id:
                    raise ValidationError(_("L'événement familial sélectionné n'est pas associé au type de congé choisi."))
                if not rec.family_event_id.min_days <= rec.duration_days <= rec.family_event_id.max_days:
                    raise ValidationError(_("La durée doit être comprise entre %s et %s jours ouvrés.") % (rec.family_event_id.min_days, rec.family_event_id.max_days))

    def _check_dates_and_hours(self):
        return self._check_fields()

    def _check_family_event_days(self):
        return self._check_fields()

    def _check_reason_required(self):
        for rec in self:
            if rec.category == "exit_permission" and not rec.reason_type:
                raise ValidationError(_("Le motif de l'autorisation de sortie est obligatoire."))

    def _run_business_checks(self):
        self._check_business_rules()
        self._check_justification_present()

    def _check_exit_monthly_limits(self):
        self._check_business_rules()

    def _check_leave_balance(self):
        self._check_business_rules()

    def _check_advance_notice(self):
        self._check_business_rules()

    def _check_no_overlap(self):
        self._check_business_rules()

    def _check_justification_present(self):
        self._check_attachment()

    def _check_actor(self, allowed_groups):
        if self.env.su or self.env.user.has_group("base.group_system"):
            return
        if not any(self.env.user.has_group(g) for g in allowed_groups):
            raise AccessError(_("Vous n'avez pas le rôle requis pour cette action."))

    def _check_attachment(self):
        for rec in self:
            if rec.requires_justification and not rec.justification_ids.filtered("file"):
                raise ValidationError(_("Un justificatif est obligatoire pour cette demande."))
            files = [(item.file, item.file_name) for item in rec.justification_ids if item.file]
            for content, filename in files:
                extension = (filename or "").rsplit(".", 1)[-1].lower()
                if extension not in ("pdf", "png", "jpg", "jpeg", "webp"):
                    raise ValidationError(_("Le justificatif doit être un PDF ou une image (PNG, JPG, JPEG, WEBP)."))
                try:
                    payload = base64.b64decode(content)
                except (ValueError, TypeError):
                    raise ValidationError(_("Le contenu du justificatif n'est pas un fichier valide."))
                signatures = {
                    "pdf": payload.startswith(b"%PDF-"),
                    "png": payload.startswith(b"\x89PNG\r\n\x1a\n"),
                    "jpg": payload.startswith(b"\xff\xd8\xff"),
                    "jpeg": payload.startswith(b"\xff\xd8\xff"),
                    "webp": len(payload) >= 12 and payload.startswith(b"RIFF") and payload[8:12] == b"WEBP",
                }
                if not signatures[extension]:
                    raise ValidationError(_("L'extension du justificatif ne correspond pas à son contenu."))

    def _check_business_rules(self):
        for rec in self:
            if rec.category == "exit_permission":
                first = rec.date_from.replace(day=1)
                next_month = first + timedelta(days=32)
                next_month = next_month.replace(day=1)
                domain = [
                    ("id", "!=", rec.id), ("employee_id", "=", rec.employee_id.id),
                    ("category", "=", "exit_permission"), ("date_from", ">=", first),
                    ("date_from", "<", next_month), ("state", "in", ("submitted", "hr_approval", "approved")),
                ]
                requests = self.search(domain)
                if len(requests) >= 3:
                    raise ValidationError(_("La limite de 3 autorisations par mois est atteinte."))
                if sum(requests.mapped("duration_hours")) + rec.duration_hours > 8:
                    raise ValidationError(_("La limite cumulée de 8 heures par mois serait dépassée."))
            if rec.leave_type_id.insea_deducts_balance:
                balance = rec.employee_id.sudo().insea_leave_balance
                if rec.state in ("submitted", "hr_approval"):
                    balance += rec.duration_days
                if balance < rec.duration_days:
                    raise ValidationError(_("Le solde annuel est insuffisant."))
                if rec.duration_days > 3 and (rec.date_from - fields.Date.context_today(rec)).days < 7:
                    raise ValidationError(_("Un congé de plus de 3 jours doit être demandé au moins 7 jours calendaires à l'avance."))
            overlapping = self.search([
                ("id", "!=", rec.id), ("employee_id", "=", rec.employee_id.id),
                ("state", "in", ("submitted", "hr_approval", "approved")),
                ("date_from", "<=", rec.date_to), ("date_to", ">=", rec.date_from),
            ])
            if rec.category == "exit_permission":
                overlapping = overlapping.filtered(lambda other: not (
                    other.category == "exit_permission" and other.date_from == rec.date_from
                    and (rec.hour_to <= other.hour_from or rec.hour_from >= other.hour_to)
                ))
            overlapping = overlapping[:1]
            if overlapping:
                raise ValidationError(_("Cette demande chevauche une demande existante en cours ou approuvée (%s).") % overlapping.name)

    def _post_notification(self, body):
        self.ensure_one()
        self.message_post(body=body, subtype_xmlid="mail.mt_comment")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "description" in vals and "reason_note" not in vals:
                vals["reason_note"] = vals.pop("description")
            if "exit_reason" in vals and "reason_type" not in vals:
                vals["reason_type"] = vals.pop("exit_reason")
            if vals.get("state", "draft") != "draft" or vals.get("refuse_reason") or vals.get("refusal_reason"):
                raise ValidationError(_("Une demande doit être créée au brouillon, sans motif de refus."))
            if vals.get("name", "Nouveau") == "Nouveau":
                vals["name"] = self.env["ir.sequence"].next_by_code("insea.leave.request") or "Nouveau"
        records = super().create(vals_list)
        for rec in records:
            partners = (rec.employee_id.user_id.partner_id | rec.manager_id.user_id.partner_id)
            hr_users = self.env.ref("insea_hr_leave_custom.group_insea_hr").users
            partners |= hr_users.mapped("partner_id")
            if partners:
                rec.message_subscribe(partner_ids=partners.ids)
        return records

    def write(self, vals):
        is_workflow = self.env.context.get("_lambda_workflow_token") is _WORKFLOW_TOKEN
        protected = {"state", "refusal_reason", "refuse_reason", "submit_date", "manager_approver_id", "manager_approval_date", "hr_approver_id", "hr_approval_date", "refused_by_id", "refused_level"}
        if not is_workflow and (protected & set(vals)):
            raise AccessError(_("Les états et motifs de refus ne peuvent être modifiés que par les actions du workflow."))
        if not is_workflow and not self.env.su and not self.env.user.has_group("base.group_system"):
            if any(r.state != "draft" for r in self):
                raise UserError(_("Une demande ne peut plus être modifiée après sa soumission."))
            if any(r.employee_id.user_id != self.env.user for r in self):
                raise AccessError(_("Vous ne pouvez modifier que vos propres brouillons."))
        return super().write(vals)

    def unlink(self):
        if any(request.state != "draft" for request in self) and not (self.env.su or self.env.user.has_group("base.group_system")):
            raise UserError(_("Seuls les brouillons peuvent être supprimés."))
        return super().unlink()

    def submit_request(self):
        self._check_actor(["insea_hr_leave_custom.group_insea_employee"])
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Seul un brouillon peut être soumis."))
            if rec.employee_id.user_id != self.env.user and not self.env.user.has_group("base.group_system"):
                raise AccessError(_("Vous ne pouvez soumettre que vos propres demandes."))
            rec._check_fields()
            rec._run_business_checks()
            if not rec.manager_id or not rec.manager_id.user_id:
                raise ValidationError(_("Un manager hiérarchique avec un compte utilisateur doit être défini pour cet employé."))
            rec.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write({"state": "submitted", "submit_date": fields.Datetime.now()})
            rec._notify_submission()
        return True

    def action_submit(self):
        return self.submit_request()

    def manager_approve(self):
        self._check_actor(["insea_hr_leave_custom.group_insea_manager", "insea_hr_leave_custom.group_insea_hr"])
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("La demande n'attend pas une décision du manager."))
            rec._check_fields()
            if rec.manager_id.user_id != self.env.user and not self.env.user.has_group("base.group_system"):
                raise AccessError(_("Seul le manager direct peut approuver cette demande."))
            rec._run_business_checks()
            new_state = "hr_approval" if rec.requires_hr_approval else "approved"
            vals = {"state": new_state, "manager_approver_id": self.env.user.id, "manager_approval_date": fields.Datetime.now()}
            rec.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write(vals)
            if new_state == "approved":
                rec._finalize_approval()
            else:
                rec._notify_hr()
        return True

    def action_manager_approve(self):
        return self.manager_approve()

    def hr_approve(self):
        self._check_actor(["insea_hr_leave_custom.group_insea_hr"])
        for rec in self:
            if rec.state != "hr_approval":
                raise UserError(_("La demande n'attend pas une validation RH."))
            rec._check_fields()
            rec._run_business_checks()
            rec.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write({"state": "approved", "hr_approver_id": self.env.user.id, "hr_approval_date": fields.Datetime.now()})
            rec._finalize_approval()
        return True

    def action_hr_approve(self):
        return self.hr_approve()

    def refuse_request(self):
        self.ensure_one()
        self._check_actor(["insea_hr_leave_custom.group_insea_manager", "insea_hr_leave_custom.group_insea_hr"])
        if self.state not in ("submitted", "hr_approval"):
            raise UserError(_("Seule une demande en validation peut être refusée."))
        return {
            "type": "ir.actions.act_window", "name": _("Refuser la demande"),
            "res_model": "insea.leave.refuse.wizard", "view_mode": "form",
            "target": "new", "context": {"default_request_id": self.id},
        }

    def action_open_refuse_wizard(self):
        return self.refuse_request()

    def _apply_refusal(self, reason):
        self.ensure_one()
        self._check_actor(["insea_hr_leave_custom.group_insea_manager", "insea_hr_leave_custom.group_insea_hr"])
        if self.state not in ("submitted", "hr_approval"):
            raise UserError(_("Seule une demande en validation peut être refusée."))
        if self.state == "submitted" and self.manager_id.user_id != self.env.user and not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Seul le manager direct peut refuser à cette étape."))
        if self.state == "hr_approval" and not self.env.user.has_group("insea_hr_leave_custom.group_insea_hr") and not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Seul le responsable RH peut refuser à cette étape."))
        if not reason or not reason.strip():
            raise ValidationError(_("Le motif du refus est obligatoire."))
        level = "hr" if self.state == "hr_approval" else "manager"
        self.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write({"state": "refused", "refuse_reason": reason.strip(), "refused_by_id": self.env.user.id, "refused_level": level})
        self._notify_refusal()
        return True

    def action_refuse(self, reason):
        return self._apply_refusal(reason)

    def _finalize_approval(self):
        self.ensure_one()
        self._create_hr_leave()
        self._notify_final_approval()

    def _create_hr_leave(self):
        return self._create_native_leave()

    def _notify_submission(self):
        self.ensure_one()
        self._post_notification(_("Demande soumise. Elle attend la décision du manager."))

    def _notify_hr(self):
        self.ensure_one()
        self._post_notification(_("Demande approuvée par le manager et transmise aux RH."))

    def _notify_refusal(self):
        self.ensure_one()
        self._post_notification(_("Demande refusée : %s") % (self.refuse_reason or ""))

    def _notify_final_approval(self):
        self.ensure_one()
        self._post_notification(_("Demande approuvée définitivement."))

    def _create_native_leave(self):
        self.ensure_one()
        if self.category == "exit_permission" or self.hr_leave_id:
            return self.hr_leave_id
        leave = self.env["hr.leave"].sudo().with_context(leave_fast_create=True).create({
            "name": self.description,
            "private_name": self.description,
            "notes": self.description,
            "employee_id": self.employee_id.id,
            "employee_ids": [(6, 0, [self.employee_id.id])],
            "holiday_type": "employee",
            "holiday_status_id": self.leave_type_id.id,
            "request_date_from": self.date_from,
            "request_date_to": self.date_to,
            "number_of_days": self.duration_days,
            # Create the native Odoo leave in the approvable state first.
            # Setting it to `validate` at creation bypasses Odoo's workflow,
            # and calling `_validate_leave_request()` directly then hits its
            # state/date guard. The custom workflow has already completed both
            # approvals, so validate it through Odoo's public action.
            "state": "confirm",
            "insea_request_id": self.id,
        })
        leave.action_validate()
        self.with_context(_lambda_workflow_token=_WORKFLOW_TOKEN).write({"hr_leave_id": leave.id})
        return leave


class AbsenceRefusalWizard(models.TransientModel):
    _name = "insea.leave.refuse.wizard"
    _description = "Motif du refus d'une demande d'absence"

    request_id = fields.Many2one("insea.leave.request", required=True, readonly=True)
    reason = fields.Text(string="Motif du refus", required=True)

    def action_confirm_refuse(self):
        self.ensure_one()
        self.request_id.action_refuse(self.reason)
        return {"type": "ir.actions.act_window_close"}

    def action_confirm(self):
        return self.action_confirm_refuse()
