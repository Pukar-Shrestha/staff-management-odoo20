# -*- coding: utf-8 -*-
from datetime import time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StaffScheduleRequirement(models.Model):
    _name = 'staff.schedule.requirement'
    _description = 'Weekly Manpower Requirement'
    _order = 'week_start desc, branch_id, date_start, job_id'

    schedule_id = fields.Many2one(
        'staff.schedule', string='Schedule', required=True, ondelete='cascade',
        index=True, check_company=True)
    branch_id = fields.Many2one(
        'staff.branch', related='schedule_id.branch_id', store=True, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', related='schedule_id.company_id', store=True, readonly=True)
    week_start = fields.Date(
        related='schedule_id.week_start', store=True, readonly=True, index=True)
    job_id = fields.Many2one(
        'hr.job', string='Job Position', required=True, check_company=True, index=True)
    date_start = fields.Datetime(string='Shift Starts', required=True, index=True)
    date_end = fields.Datetime(string='Shift Ends', required=True, index=True)
    required_count = fields.Integer(string='Employees Required', required=True, default=1)
    actual_count = fields.Integer(
        string='Employees Scheduled', compute='_compute_staffing', store=True)
    shortage_count = fields.Integer(
        string='Shortage', compute='_compute_staffing', store=True)
    surplus_count = fields.Integer(
        string='Surplus', compute='_compute_staffing', store=True)
    staffing_status = fields.Selection(
        [
            ('understaffed', 'Understaffed'),
            ('adequate', 'Adequately Staffed'),
            ('overstaffed', 'Overstaffed'),
        ],
        string='Staffing Status', compute='_compute_staffing', store=True, index=True)

    @api.depends(
        'required_count', 'schedule_id.line_ids.job_id',
        'schedule_id.line_ids.date_start', 'schedule_id.line_ids.date_end',
        'job_id', 'date_start', 'date_end')
    def _compute_staffing(self):
        schedule_lines = self.env['staff.schedule.line']
        for requirement in self:
            if not requirement.schedule_id or not requirement.job_id:
                actual_count = 0
            else:
                actual_count = schedule_lines.search_count([
                    ('schedule_id', '=', requirement.schedule_id.id),
                    ('job_id', '=', requirement.job_id.id),
                    ('date_start', '<=', requirement.date_start),
                    ('date_end', '>=', requirement.date_end),
                ])
            requirement.actual_count = actual_count
            requirement.shortage_count = max(requirement.required_count - actual_count, 0)
            requirement.surplus_count = max(actual_count - requirement.required_count, 0)
            if actual_count < requirement.required_count:
                requirement.staffing_status = 'understaffed'
            elif actual_count > requirement.required_count:
                requirement.staffing_status = 'overstaffed'
            else:
                requirement.staffing_status = 'adequate'

    @api.constrains('required_count')
    def _check_required_count(self):
        for requirement in self:
            if requirement.required_count <= 0:
                raise ValidationError(_('The number of required employees must be greater than zero.'))

    @api.constrains('schedule_id', 'job_id', 'date_start', 'date_end')
    def _check_requirement_window(self):
        for requirement in self:
            if not requirement.schedule_id or not requirement.date_start or not requirement.date_end:
                continue
            if requirement.date_start >= requirement.date_end:
                raise ValidationError(_('A requirement must end after it starts.'))

            local_start = fields.Datetime.context_timestamp(requirement, requirement.date_start)
            local_end = fields.Datetime.context_timestamp(requirement, requirement.date_end)
            week_start = requirement.schedule_id.week_start
            week_end = week_start + timedelta(days=7)
            if (local_start.date() < week_start or local_start.date() >= week_end
                    or local_end.date() < week_start or local_end.date() > week_end
                    or (local_end.date() == week_end and local_end.time() != time.min)):
                raise ValidationError(
                    _('Requirements must start and end within the schedule week.'))

            overlapping_requirement = self.search([
                ('id', '!=', requirement.id),
                ('schedule_id', '=', requirement.schedule_id.id),
                ('job_id', '=', requirement.job_id.id),
                ('date_start', '<', requirement.date_end),
                ('date_end', '>', requirement.date_start),
            ], limit=1)
            if overlapping_requirement:
                raise ValidationError(_(
                    'Requirements for the same job position cannot overlap in one schedule.'))
