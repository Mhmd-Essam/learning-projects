from odoo import models, fields, api
from odoo.exceptions import UserError


class EquipmentItem(models.Model):
    _name = "equipment.item"
    _description = "Equipment Item"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Equipment Name", required=True)
    status = fields.Selection(
        [
            ("available", "Available"),
            ("rented", "Rented"),
            ("inspection", "In Inspection"),
            ("maintenance", "In Maintenance"),
        ],
        string="Status",
        default="available",
        tracking=True,
    )
    type = fields.Selection(
        [("electrical", "Electrical"), ("mechanical", "Mechanical")],
        string="Type",
        required=True,
    )
    description = fields.Text(string="Description")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    equipment_parcode = fields.Char(
        string="Equipment Barcode",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: "New",
    )
    maintenance_notes = fields.Text(string="Maintenance Notes")
    rental_ids = fields.One2many("equipment.rental", "equipment_id")
    rental_count = fields.Integer(compute="_compute_rental_count")

    @api.depends("rental_ids")
    def _compute_rental_count(self):
        for record in self:
            record.rental_count = len(record.rental_ids)

    def _get_item_sequence(self, company):
        sequence = (
            self.env["ir.sequence"]
            .sudo()
            .search([("code", "=", "equipment.item"), ("company_id", "=", company.id)])
        )
        if not sequence:
            sequence = (
                self.env["ir.sequence"]
                .sudo()
                .create(
                    {
                        "name": f"Equipment Item Sequence for - {company.name}",
                        "code": "equipment.item",
                        "prefix": "EQP-",
                        "padding": 4,
                        "number_increment": 1,
                        "company_id": company.id,
                    }
                )
            )
        return sequence.next_by_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            name = vals.get("name")
            company_id = vals.get("company_id")
            if vals.get("equipment_parcode", "New") == "New":
                company = self.env["res.company"].browse(company_id) or self.env.company
                vals["equipment_parcode"] = self._get_item_sequence(company)
            existing_equipment = self.env["equipment.item"].search(
                [("name", "=", name), ("company_id", "=", company_id)]
            )
            if existing_equipment:
                raise UserError(
                    "Equipment with the same name already exists in this company."
                )

        return super(EquipmentItem, self).create(vals_list)

    def unlink(self):
        for record in self:
            if record.status == "rented":
                existing_equipment = self.env["equipment.rental"].search(
                    [("equipment_id", "=", record.id), ("status", "=", "ongoing")]
                )
                if existing_equipment:
                    raise UserError("Cannot delete equipment that is currently rented.")
        return super(EquipmentItem, self).unlink()

    def write(self, vals):
        for record in self:
            if "name" in vals:
                new_name = vals["name"]
                company_id = record.company_id.id
                company = self.env["res.company"].browse(company_id)
                existing_equipment = self.env["equipment.item"].search(
                    [
                        ("name", "=", new_name),
                        ("company_id", "=", company_id),
                        ("id", "!=", record.id),
                    ]
                )
                if existing_equipment:
                    raise UserError(
                        f"Equipment with the same name already exists in {company.name}."
                    )
        return super(EquipmentItem, self).write(vals)

    def action_view_rentals(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Rentals",
            "res_model": "equipment.rental",
            "view_mode": "tree,form",
            "domain": [("equipment_id", "=", self.id)],
        }

    def action_inspect(self):
        self.ensure_one()
        rental = self.env["equipment.rental"].search(
            [
                ("equipment_id", "=", self.id),
                ("status", "=", "completed"),
                ("actual_return_date", "!=", False),
            ],
            order="actual_return_date desc",
            limit=1,
        )

        if not rental:
            raise UserError("not found equipment with that id in the inspection status")

        return {
            "type": "ir.actions.act_window",
            "name": "Equipment Inspection",
            "res_model": "equipment.inspection.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_rental_id": rental.id},
        }
