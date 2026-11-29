import base64
import mimetypes

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class LeaveJustification(models.Model):
    _name = "insea.leave.justification"
    _description = "Justificatif d'une demande d'absence"
    _order = "upload_date, id"

    name = fields.Char(required=True, string="Description")
    request_id = fields.Many2one("insea.leave.request", required=True, ondelete="cascade", index=True)
    file = fields.Binary(string="Fichier", required=True, attachment=True)
    file_name = fields.Char(string="Nom du fichier", required=True)
    file_mimetype = fields.Char(compute="_compute_file_mimetype", store=True)
    upload_date = fields.Datetime(default=fields.Datetime.now, readonly=True)
    uploaded_by_id = fields.Many2one("res.users", default=lambda self: self.env.user, readonly=True)

    def action_download(self):
        """Open the attached file through Odoo's access-checked content route."""
        self.ensure_one()
        self.check_access_rights("read")
        self.check_access_rule("read")
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self._name}/{self.id}/file?filename_field=file_name&download=true",
            "target": "new",
        }

    @api.depends("file_name")
    def _compute_file_mimetype(self):
        for record in self:
            record.file_mimetype = mimetypes.guess_type(record.file_name or "")[0] or "application/octet-stream"

    @api.constrains("file", "file_name")
    def _check_file_type(self):
        for record in self:
            extension = (record.file_name or "").rsplit(".", 1)[-1].lower()
            if extension not in ("pdf", "png", "jpg", "jpeg", "webp"):
                raise ValidationError(_("Le fichier doit être un PDF ou une image PNG/JPG/JPEG/WEBP."))
            try:
                payload = base64.b64decode(record.file or b"")
            except (ValueError, TypeError):
                raise ValidationError(_("Le contenu du justificatif n'est pas valide."))
            signatures = {
                "pdf": payload.startswith(b"%PDF-"),
                "png": payload.startswith(b"\x89PNG\r\n\x1a\n"),
                "jpg": payload.startswith(b"\xff\xd8\xff"),
                "jpeg": payload.startswith(b"\xff\xd8\xff"),
                "webp": len(payload) >= 12 and payload.startswith(b"RIFF") and payload[8:12] == b"WEBP",
            }
            if not signatures[extension]:
                raise ValidationError(_("L'extension ne correspond pas au contenu du fichier."))

    def _check_draft_owner(self):
        if self.env.su or self.env.user.has_group("base.group_system"):
            return
        for record in self:
            if record.request_id.state != "draft" or record.request_id.user_id != self.env.user:
                raise AccessError(_("Les justificatifs ne peuvent être modifiés que par l'employé propriétaire d'un brouillon."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["upload_date"] = fields.Datetime.now()
            vals["uploaded_by_id"] = self.env.user.id
        records = super().create(vals_list)
        records._check_draft_owner()
        return records

    def write(self, vals):
        if {"upload_date", "uploaded_by_id"} & set(vals):
            raise AccessError(_("La date et l'auteur du téléversement sont gérés par le système."))
        self._check_draft_owner()
        return super().write(vals)

    def unlink(self):
        self._check_draft_owner()
        return super().unlink()
