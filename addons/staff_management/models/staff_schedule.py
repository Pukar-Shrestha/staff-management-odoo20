# -*- coding: utf-8 -*-
from datetime import time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class StaffSchedule(models.Model):
    _name = 'staff.schedule'
    _description = 'Weekly Staff Schedule'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'week_start desc, branch_id'
    _rec_name = 'name'

    name = fields.Char(string='Schedule', compute='_compute_name', store=True)
    branch_id = fields.Many2one(
        'staff.branch', string='Branch', required=True, index=True,
        check_company=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', related='branch_id.company_id', store=True, readonly=True)
    week_start = fields.Date(
        string='Week Starting', required=True, default=lambda self: self._default_week_start(),
        tracking=True)
    line_ids = fields.One2many(
        'staff.schedule.line', 'schedule_id', string='Shifts', copy=True)
    requirement_ids = fields.One2many(
        'staff.schedule.requirement', 'schedule_id', string='Manpower Requirements', copy=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('published', 'Published')],
        string='Status', default='draft', required=True, tracking=True, copy=False)
    published_by = fields.Many2one('res.users', string='Published By', readonly=True, copy=False)
    published_on = fields.Datetime(string='Published On', readonly=True, copy=False)
    company_currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', string='Currency', readonly=True)
    scheduled_hours = fields.Float(
        string='Scheduled Hours', compute='_compute_workforce_summary', store=True,
        compute_sudo=True, digits=(16, 2), groups='staff_management.group_staff_manager')
    required_hours = fields.Float(
        string='Required Hours', compute='_compute_workforce_summary', store=True,
        compute_sudo=True, digits=(16, 2), groups='staff_management.group_staff_manager')
    hours_variance = fields.Float(
        string='Hours Variance', compute='_compute_workforce_summary', store=True,
        compute_sudo=True, digits=(16, 2), groups='staff_management.group_staff_manager',
        help='Scheduled hours minus required hours; negative values indicate a shortfall.')
    estimated_gross_wage_cost = fields.Monetary(
        string='Estimated Gross Wage Cost', currency_field='company_currency_id',
        compute='_compute_workforce_summary', store=True, compute_sudo=True,
        groups='hr.group_hr_manager',
        help='Estimated from monthly gross wages and scheduled hours; excludes benefits and overtime.')
    cost_missing_shifts = fields.Integer(
        string='Shifts Without Wage Data', compute='_compute_workforce_summary',
        store=True, compute_sudo=True, groups='hr.group_hr_manager')

    _branch_week_unique = models.Constraint(
        'unique(branch_id, week_start)',
        'A schedule already exists for this branch and week.')

    @api.depends(
        'line_ids.duration',
        'line_ids.employee_id.current_version_id.wage',
        'line_ids.employee_id.current_version_id.resource_calendar_id.hours_per_week',
        'requirement_ids.required_count',
        'requirement_ids.date_start',
        'requirement_ids.date_end',
    )
    def _compute_workforce_summary(self):
        for schedule in self:
            lines = schedule.line_ids
            requirements = schedule.requirement_ids
            schedule.scheduled_hours = sum(lines.mapped('duration'))
            schedule.required_hours = sum(
                (requirement.date_end - requirement.date_start).total_seconds() / 3600
                * requirement.required_count
                for requirement in requirements
                if requirement.date_start and requirement.date_end
            )
            schedule.hours_variance = schedule.scheduled_hours - schedule.required_hours

            estimated_cost = 0.0
            missing_wage_count = 0
            for line in lines:
                version = line.employee_id.current_version_id
                weekly_hours = version.resource_calendar_id.hours_per_week
                if not version.wage or not weekly_hours:
                    missing_wage_count += 1
                    continue
                hourly_wage = version.wage * 12 / (52 * weekly_hours)
                estimated_cost += hourly_wage * line.duration
            schedule.estimated_gross_wage_cost = estimated_cost
            schedule.cost_missing_shifts = missing_wage_count

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('state', 'draft') != 'draft' for vals in vals_list):
            raise UserError(_('Schedules must be created in draft.'))
        return super().create(vals_list)

    @api.model
    def _default_week_start(self):
        today = fields.Date.context_today(self)
        return today - timedelta(days=today.weekday())

    @api.depends('branch_id.name', 'week_start')
    def _compute_name(self):
        for schedule in self:
            schedule.name = '%s - %s' % (
                schedule.branch_id.name or _('New'),
                schedule.week_start or '',
            )

    @api.constrains('week_start')
    def _check_week_start(self):
        for schedule in self:
            if schedule.week_start and schedule.week_start.weekday() != 0:
                raise ValidationError(_('The schedule week must start on a Monday.'))

    def write(self, vals):
        if any(schedule.state != 'draft' for schedule in self):
            raise UserError(_('Published schedules cannot be modified.'))
        if 'state' in vals:
            raise UserError(_('Use the Publish action to publish a schedule.'))
        return super().write(vals)

    def action_publish(self):
        for schedule in self:
            if schedule.state != 'draft':
                raise UserError(_('Only draft schedules can be published.'))
            if not schedule.line_ids:
                raise ValidationError(_('Add at least one shift before publishing.'))
            schedule.line_ids._check_shift_availability()
            super(StaffSchedule, schedule).write({
                'state': 'published',
                'published_by': self.env.user.id,
                'published_on': fields.Datetime.now(),
            })
        return True


class StaffScheduleLine(models.Model):
    _name = 'staff.schedule.line'
    _description = 'Scheduled Employee Shift'
    _order = 'date_start, employee_id'

    name = fields.Char(string='Shift', compute='_compute_name', compute_sudo=True)
    schedule_id = fields.Many2one(
        'staff.schedule', string='Schedule', required=True, ondelete='cascade',
        index=True, check_company=True)
    branch_id = fields.Many2one(
        'staff.branch', related='schedule_id.branch_id', store=True, readonly=True)
    company_id = fields.Many2one(
        'res.company', related='schedule_id.company_id', store=True, readonly=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, index=True, ondelete='restrict',
        check_company=True)
    job_id = fields.Many2one(
        'hr.job', string='Job Position', required=True, check_company=True)
    date_start = fields.Datetime(string='Shift Starts', required=True, index=True)
    date_end = fields.Datetime(string='Shift Ends', required=True, index=True)
    duration = fields.Float(
        string='Hours', compute='_compute_duration', store=True, digits=(16, 2))
    exchange_requester_ids = fields.One2many(
        'staff.shift.exchange', 'requester_shift_id', string='Exchange Requests')
    exchange_target_ids = fields.One2many(
        'staff.shift.exchange', 'target_shift_id', string='Exchange Offers')
    deployment_request_id = fields.Many2one(
        'staff.branch.deployment', string='Deployment', readonly=True, copy=False,
        ondelete='restrict')

    @api.depends('employee_id.name', 'job_id.name', 'date_start', 'date_end')
    def _compute_name(self):
        for line in self:
            if not line.employee_id or not line.job_id or not line.date_start or not line.date_end:
                line.name = _('New Shift')
                continue
            start = fields.Datetime.context_timestamp(line, line.date_start)
            end = fields.Datetime.context_timestamp(line, line.date_end)
            line.name = _(
                '%(employee)s / %(job)s / %(start)s-%(end)s',
                employee=line.employee_id.name,
                job=line.job_id.name,
                start=start.strftime('%Y-%m-%d %H:%M'),
                end=end.strftime('%H:%M'),
            )

    @api.depends('date_start', 'date_end')
    def _compute_duration(self):
        for line in self:
            if line.date_start and line.date_end:
                line.duration = (line.date_end - line.date_start).total_seconds() / 3600
            else:
                line.duration = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        schedules = self.env['staff.schedule'].browse(
            [vals.get('schedule_id') for vals in vals_list if vals.get('schedule_id')])
        if any(schedule.state != 'draft' for schedule in schedules):
            raise UserError(_('Shifts can only be added to draft schedules.'))
        return super().create(vals_list)

    def write(self, vals):
        schedules = self.mapped('schedule_id')
        if vals.get('schedule_id'):
            schedules |= self.env['staff.schedule'].browse(vals['schedule_id'])
        if any(schedule.state != 'draft' for schedule in schedules):
            raise UserError(_('Shifts in published schedules cannot be modified.'))
        return super().write(vals)

    def unlink(self):
        if any(line.schedule_id.state != 'draft' for line in self):
            raise UserError(_('Shifts in published schedules cannot be deleted.'))
        return super().unlink()

    @api.model
    def _create_deployment_shift(self, deployment):
        deployment.ensure_one()
        requirement = deployment.requirement_id.sudo()
        if (deployment.state != 'requested'
                or requirement.schedule_id.state != 'published'
                or deployment.employee_id.branch_id == requirement.branch_id):
            raise ValidationError(_('This request cannot create a destination deployment shift.'))
        return super(StaffScheduleLine, self).create({
            'schedule_id': requirement.schedule_id.id,
            'employee_id': deployment.employee_id.id,
            'job_id': requirement.job_id.id,
            'date_start': requirement.date_start,
            'date_end': requirement.date_end,
            'deployment_request_id': deployment.id,
        })

    @api.constrains('date_start', 'date_end', 'schedule_id', 'employee_id', 'job_id')
    def _check_shift_availability(self):
        for line in self:
            if not line.date_start or not line.date_end:
                continue
            if line.date_start >= line.date_end:
                raise ValidationError(_('A shift must end after it starts.'))

            local_start = fields.Datetime.context_timestamp(line, line.date_start)
            local_end = fields.Datetime.context_timestamp(line, line.date_end)
            week_start = line.schedule_id.week_start
            week_end = week_start + timedelta(days=7)
            if (local_start.date() < week_start or local_start.date() >= week_end
                    or local_end.date() < week_start or local_end.date() > week_end
                    or (local_end.date() == week_end and local_end.time() != time.min)):
                raise ValidationError(
                    _('Shifts must start and end within the schedule week.'))

            overlapping_shift = self.sudo().search([
                ('id', '!=', line.id),
                ('employee_id', '=', line.employee_id.id),
                ('date_start', '<', line.date_end),
                ('date_end', '>', line.date_start),
            ], limit=1)
            if overlapping_shift:
                raise ValidationError(_(
                    '%(employee)s already has an overlapping shift.',
                    employee=line.employee_id.name,
                ))

            approved_leave = self.env['hr.leave'].sudo().search([
                ('employee_id', '=', line.employee_id.id),
                ('state', '=', 'validate'),
                ('date_from', '<', line.date_end),
                ('date_to', '>', line.date_start),
            ], limit=1)
            if approved_leave:
                raise ValidationError(_(
                    '%(employee)s has approved time off during this shift.',
                    employee=line.employee_id.name,
                ))
