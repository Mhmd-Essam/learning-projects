from odoo import models, fields, api


class EquipmentInspection(models.Model):
    _name = "equipment.inspection"
    _description = "Equipment Inspection"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    
    rental_id = fields.Many2one(
        "equipment.rental", string="Rental", required=True, tracking=True
    )
    
    equipment_id = fields.Many2one(
        related="rental_id.equipment_id", string="Equipment", readonly=True, store=True
    )
    return_date = fields.Datetime(
            related="rental_id.actual_return_date", string="Return Date", readonly=True, store=True
    )
    
    returned_by = fields.Many2one(
        related="rental_id.returned_by", string="Returned By", readonly=True, store=True
    )
    
    inspection_date = fields.Datetime(
        string="Inspection Date", default=fields.Datetime.now, required=True
    )
    inspector_id = fields.Many2one(
        "res.users", string="Inspector", default=lambda self: self.env.user, readonly=True
    )
    inspection_notes = fields.Text(string="Inspection Notes")
    
    result=fields.Selection(
        [("good", "Good"), ("needs_maintenance", "Needs Maintenance")],
        string="Inspection Result",
        required=True,
        tracking=True
    )
        