# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StaffBranch(models.Model):
    """Business branch configuration for multi-branch staff management."""
    _name = 'staff.branch'
    _description = 'Business Branch'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name, id'

    name = fields.Char(string='Branch Name', required=True, tracking=True)
    code = fields.Char(string='Branch Code', required=True, copy=False, tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company, index=True, tracking=True)
    manager_id = fields.Many2one(
        'hr.employee', string='Branch Manager', tracking=True, check_company=True,
        help="Manager responsible for scheduling and operations at this branch.")
    manager_user_id = fields.Many2one(
        'res.users', string='Manager User', related='manager_id.user_id',
        store=True, readonly=True)
    work_location_id = fields.Many2one(
        'hr.work.location', string='Work Location', check_company=True,
        help="Standard Odoo HR Work Location linked to this branch.")
    address_id = fields.Many2one(
        'res.partner', string='Address', check_company=True)
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    resource_calendar_id = fields.Many2one(
        'resource.calendar', string='Operating Schedule', check_company=True,
        help="Default working hours for employees assigned to this branch.")
    notes = fields.Text(string='Notes')

    employee_ids = fields.One2many(
        'hr.employee', 'branch_id', string='Assigned Employees')
    public_employee_ids = fields.One2many(
        'hr.employee.public', 'branch_id', string='Assigned Employees', readonly=True)
    employee_count = fields.Integer(
        string='Employees', compute='_compute_employee_count')

    @api.constrains('code', 'company_id')
    def _check_unique_code(self):
        for branch in self:
            if not branch.code:
                continue
            duplicate = self.search([
                ('id', '!=', branch.id),
                ('code', '=ilike', branch.code.strip()),
                ('company_id', '=', branch.company_id.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    _("Branch code '%s' already exists in company '%s'.",
                      branch.code, branch.company_id.name)
                )

    def _compute_employee_count(self):
        counts = dict(
            self.env['hr.employee'].sudo()._read_group(
                [('branch_id', 'in', self.ids)],
                ['branch_id'],
                ['__count'],
            )
        )
        for branch in self:
            branch.employee_count = counts.get(branch, 0)

    @api.onchange('work_location_id')
    def _onchange_work_location_id(self):
        if self.work_location_id and self.work_location_id.address_id and not self.address_id:
            self.address_id = self.work_location_id.address_id

    def action_open_employees(self):
        """Open employees assigned to this branch (respecting HR privacy)."""
        self.ensure_one()
        if self.env.user.has_group('hr.group_hr_user'):
            res_model = 'hr.employee'
            search_view_id = self.env.ref('hr.view_employee_filter').id
        else:
            res_model = 'hr.employee.public'
            search_view_id = self.env.ref('hr.hr_employee_public_view_search').id
        return {
            'name': _('Employees - %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': res_model,
            'view_mode': 'list,kanban,form',
            'views': [(False, 'list'), (False, 'kanban'), (False, 'form')],
            'search_view_id': [search_view_id, 'search'],
            'domain': [('branch_id', '=', self.id)],
            'context': {'default_branch_id': self.id},
        }

