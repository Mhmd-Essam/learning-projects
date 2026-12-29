from datetime import timedelta

from odoo import models, fields, api
from odoo.exceptions import UserError
from odoo.exceptions import ValidationError

import logging

_logger = logging.getLogger(__name__)


class EquipmentRental(models.Model):
    _name = "equipment.rental"
    _description = "Equipment Rental"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    author = fields.Many2one(
        "res.users", string="Author", default=lambda self: self.env.user, readonly=True
    )
    customer_id = fields.Many2one("res.partner", string="Customer", tracking=True)
    customer_contact = fields.Char(string="Customer Contact", required=True)
    equipment_id = fields.Many2one(
        "equipment.item", string="Equipment", required=True, tracking=True
    )
    rental_from = fields.Datetime(string="Rental Start", required=True, tracking=True)
    rental_to = fields.Datetime(string="Expected Return", required=True)
    actual_return_date = fields.Datetime(string="Actual Return Date")
    status = fields.Selection(
        [("ongoing", "Ongoing"), ("completed", "Completed")],
        string="Status",
        default="ongoing",
        tracking=True,
    )
    rental_duration = fields.Integer(
        string="Rental Duration", compute="_compute_rental_duration", store=True
    )
    is_return_date_invalid = fields.Boolean(compute="_compute_is_return_date_invalid")
    is_return_date_valid = fields.Boolean(compute="_compute_is_return_date_valid")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    is_overdue = fields.Boolean(
        string="Is Overdue", compute="_compute_is_overdue", search="_search_is_overdue"
    )
    grace_period_days = fields.Integer(
        string="Grace Period (Days)",
        default=2,
        help="Number of days after the expected return date before considering the rental overdue.",
    )
    overdue_notified = fields.Boolean(
        string="Overdue Notified",
        default=False,
        copy=False,
        help="Indicates whether the customer has been notified about the overdue rental.",
    )
    
    returned_by = fields.Many2one(
    "res.users",
    string="Returned By",
    readonly=True,
    copy=False,
    )
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            equipment = self.env["equipment.item"].browse(vals.get("equipment_id"))
            if equipment.status in ("inspection","maintenance"):
                raise UserError("Cannot rent this equipment: it is waiting for inspection or under maintenance.")
            equipment.status = "rented"
        return super(EquipmentRental, self).create(vals_list)

    def write(self, vals):
        if "equipment_id" in vals:
            new_equipment = self.env["equipment.item"].browse(vals.get("equipment_id"))
            if new_equipment.status in ("inspection","maintenance"):
                raise UserError("Cannot rent this equipment: it is waiting for inspection or under maintenance.")
            self.equipment_id.status = "available"
            new_equipment.status = "rented"
        return super(EquipmentRental, self).write(vals)

    def unlink(self):
        for rental in self:
            if rental.status == "ongoing":
                raise UserError("Cannot delete an ongoing rental.")
            rental.equipment_id.status = "available"
        return super(EquipmentRental, self).unlink()

    def return_equipment(self):
        for rental in self:
            if rental.status != "ongoing":
                raise UserError("Only ongoing rentals can be returned.")
            if fields.Datetime.now() < rental.rental_to:
                raise UserError(
                    "Cannot return equipment before the expected return date."
                )
            rental.status = "completed"
            rental.actual_return_date = fields.Datetime.now()
            rental.equipment_id.status = "available"

    @api.depends("rental_from", "actual_return_date")
    def _compute_rental_duration(self):
        for rental in self:
            if rental.actual_return_date and rental.rental_from:
                rental.rental_duration = (
                    rental.actual_return_date - rental.rental_from
                ).days
            else:
                rental.rental_duration = 0

    @api.depends("actual_return_date", "rental_to")
    def _compute_is_return_date_invalid(self):
        for record in self:
            record.is_return_date_invalid = bool(
                record.actual_return_date
                and record.rental_to
                and record.actual_return_date > record.rental_to
            )

    @api.depends("rental_to", "actual_return_date", "grace_period_days", "status")
    def _compute_is_overdue(self):
        for record in self:
            if record.status == "ongoing" and record.rental_to:
                overdue_date = record.rental_to + timedelta(
                    days=record.grace_period_days
                )
                record.is_overdue = fields.Datetime.now() > overdue_date
            else:
                record.is_overdue = False

    @api.depends("actual_return_date", "rental_to")
    def _compute_is_return_date_valid(self):
        for record in self:
            record.is_return_date_valid = bool(
                record.actual_return_date
                and record.rental_to
                and record.actual_return_date <= record.rental_to
            )
    def action_return(self):
        self.ensure_one()
        if self.status !="ongoing":
            raise UserError("Only ongoing rentals can be returned.")
        self.write({
            "status":"completed",
            "actual_return_date":fields.Datetime.now(),
            "returned_by":self.env.user.id,
        })
        self.equipment_id.status = "inspection"
        
        return{
            "type":"ir.actions.act_window", 
            "name":"Equipment Inspection",
            "res_model":"equipment.inspection.wizard",
            "view_mode":"form",
            "target":"new",
            "context": {"default_rental_id": self.id}
        }
        

    

    @api.constrains("rental_from", "rental_to")
    def _check_rental_dates(self):
        for record in self:
            if record.rental_from and record.rental_to:
                if record.rental_from >= record.rental_to:
                    raise UserError(
                        "Rental start date must be before the expected return date."
                    )

    @api.constrains("equipment_id", "rental_from", "rental_to")
    def _check_rental_overlap(self):
        for record in self:
            if not (record.equipment_id and record.rental_from and record.rental_to):
                continue
            overlapping_count = self.search_count(
                [
                    ("equipment_id", "=", record.equipment_id.id),
                    ("id", "!=", record.id),
                    ("status", "=", "ongoing"),
                    ("rental_from", "<", record.rental_to),
                    ("rental_to", ">", record.rental_from),
                ]
            )
            if overlapping_count:
                raise ValidationError(
                    "This equipment is already rented during the selected period."
                )

    def _search_is_overdue(self, operator, value):
        now = fields.Datetime.now()
        ongoing = self.search([("status", "=", "ongoing")])
        overdue_ids = ongoing.filtered(
            lambda r: now > (r.rental_to + timedelta(days=r.grace_period_days))
        ).ids
        if operator == "=" and value:
            return [("id", "in", overdue_ids)]
        elif operator == "=" and not value:
            return [("id", "not in", overdue_ids)]
        elif operator == "!=" and value:
            return [("id", "not in", overdue_ids)]
        elif operator == "!=" and not value:
            return [("id", "in", overdue_ids)]
        else:
            return [
                ("id", "in", [])
            ]  # Return an empty domain for unsupported operators

    def _cron_notify_overdue_rentals(self):
        now = fields.Datetime.now()
        overdue_rentals = self.search(
            ["&", ("is_overdue", "=", True), ("overdue_notified", "=", False)]
        )
        _logger.info("Overdue rentals found: %s", len(overdue_rentals))

        for overdue in overdue_rentals:
            overdue.activity_schedule(
                "mail.mail_activity_data_todo",
                summary="Overdue Rental Notification",
                note="This rental is overdue. Please take necessary action.",
                user_id=(overdue.author or overdue.create_uid).id,
            )
            message = (
                f"Overdue: {overdue.equipment_id.name} rented by {overdue.customer_id.name} "
                f"was due on {overdue.rental_to} and is still not returned."
            )
            overdue.message_post(body=message)
            overdue.overdue_notified = True
            _logger.info("Notification sent for rental ID: %s", overdue.id)
            
