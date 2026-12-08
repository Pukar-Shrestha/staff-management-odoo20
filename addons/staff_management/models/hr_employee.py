# -*- coding: utf-8 -*-
from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    branch_id = fields.Many2one(
        'staff.branch', string='Branch', tracking=True, index=True, check_company=True,
        help="Primary business branch where this employee is assigned.")

    @api.onchange('branch_id')
    def _onchange_branch_id(self):
        if self.branch_id:
            if self.branch_id.work_location_id and not self.work_location_id:
                self.work_location_id = self.branch_id.work_location_id
            if self.branch_id.resource_calendar_id and not self.resource_calendar_id:
                self.resource_calendar_id = self.branch_id.resource_calendar_id

