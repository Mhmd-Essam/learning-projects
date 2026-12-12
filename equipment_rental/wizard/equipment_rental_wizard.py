from odoo import models, fields, api
from datetime import timedelta
 
class EquipmentRentalWizard(models.TransientModel):
    _name = "equipment.rental.wizard"
    _description = "Equipment Rental Wizard"

    customer_id = fields.Many2one("res.partner", string="Customer", required=True)
    customer_contact = fields.Char(string="Customer Contact", required=True)
    equipment_id = fields.Many2one("equipment.item", string="Equipment", required=True)
    rental_from = fields.Datetime(string="Rental Start", required=True)
    rental_days = fields.Integer(string="Rental Duration (Days)", required=True, default=1)
    rental_to = fields.Datetime(string="Expected Return", compute="_compute_rental_to")
    @api.depends("rental_from", "rental_days")
    def _compute_rental_to(self):
        for record in self:
            if record.rental_from and record.rental_days:
                record.rental_to = record.rental_from + timedelta(days=record.rental_days)
            else:
                record.rental_to = False

    def action_create_rental(self):
        self.ensure_one()
        self.env["equipment.rental"].create(
            {
                "customer_id": self.customer_id.id,
                "customer_contact": self.customer_contact,
                "equipment_id": self.equipment_id.id,
                "rental_from": self.rental_from,
                "rental_to": self.rental_to,
            }
        )