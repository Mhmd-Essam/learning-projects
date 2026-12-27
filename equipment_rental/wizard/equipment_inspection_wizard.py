from odoo import models, fields, api

class EquipmentInspectionWizard(models.TransientModel):
    _name = "equipment.inspection.wizard"
    _description = "Equipment Inspection Wizard"
    
    rental_id = fields.Many2one("equipment.rental", string="Rental", required=True)
    
    inspection_notes=fields.Char(string="Inspection Note", required=True)
    
    result=fields.Selection(
        [("good", "Good"), ("needs_maintenance", "Needs Maintenance")],
        string="Inspection Result",
        required=True,
        tracking=True
    )   
    
    
    def action_confirm(self):
        self.ensure_one()
        self.env["equipment.inspection"].create({
            "rental_id":self.rental_id.id,
            "inspection_notes":self.inspection_notes,
            "result":self.result
        })
        
        if self.result == "good":
            self.rental_id.equipment_id.status="available"
        else:
            self.rental_id.equipment_id.status="maintenance"
    