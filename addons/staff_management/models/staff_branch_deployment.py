# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .staff_eligibility import get_available_employees


class StaffBranchDeployment(models.Model):
    _name = 'staff.branch.deployment'
    _description = 'Temporary Inter-Branch Deployment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(string='Deployment', compute='_compute_name', store=True)
    requirement_id = fields.Many2one(
        'staff.schedule.requirement', string='Destination Requirement', required=True,
        readonly=True, ondelete='restrict', check_company=True, tracking=True)
    employee_id = fields.Many2one(
        'hr.employee.public', string='Employee to Deploy', check_company=True, tracking=True)
    recommended_employee_ids = fields.Many2many(
        'hr.employee.public', string='Available Employees',
        compute='_compute_recommended_employee_ids', compute_sudo=True)
    source_branch_id = fields.Many2one(
        'staff.branch', string='Home Branch', readonly=True, index=True, tracking=True)
    branch_id = fields.Many2one(
        'staff.branch', string='Destination Branch',
        related='requirement_id.branch_id', store=True, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', related='requirement_id.company_id', store=True, readonly=True)
    job_id = fields.Many2one(
        'hr.job', related='requirement_id.job_id', store=True, readonly=True)
    date_start = fields.Datetime(
        string='Deployment Starts', related='requirement_id.date_start',
        store=True, readonly=True)
    date_end = fields.Datetime(
        string='Deployment Ends', related='requirement_id.date_end',
        store=True, readonly=True)
    schedule_line_id = fields.Many2one(
        'staff.schedule.line', string='Destination Shift', readonly=True, copy=False)
    reason = fields.Char(string='Reason')
    requested_by = fields.Many2one(
        'res.users', string='Requested By', required=True, readonly=True, tracking=True)
    state = fields.Selection(
        [
            ('requested', 'Awaiting Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Status', default='requested', required=True, tracking=True, index=True)
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True)
    approved_on = fields.Datetime(string='Approved On', readonly=True)
    rejected_by = fields.Many2one('res.users', string='Rejected By', readonly=True)
    rejected_on = fields.Datetime(string='Rejected On', readonly=True)

    @api.depends(
        'employee_id.name', 'source_branch_id.name', 'branch_id.name', 'date_start')
    def _compute_name(self):
        for deployment in self:
            deployment.name = _(
                '%(employee)s from %(source)s to %(destination)s - %(date)s',
                employee=deployment.employee_id.name or _('New'),
                source=deployment.source_branch_id.name or _('Home Branch'),
                destination=deployment.branch_id.name or _('New'),
                date=deployment.date_start or '',
            )

    @api.model
    def _user_can_manage_branch(self, branch):
        if not self.env.user.has_group('staff_management.group_staff_manager'):
            return False
        return (
            self.env.user.has_group('staff_management.group_staff_admin')
            or branch.manager_user_id == self.env.user
        )

    @api.model
    def _requirement_has_shortage(self, requirement):
        actual_count = self.env['staff.schedule.line'].sudo().search_count([
            ('schedule_id', '=', requirement.schedule_id.id),
            ('job_id', '=', requirement.job_id.id),
            ('date_start', '<=', requirement.date_start),
            ('date_end', '>=', requirement.date_end),
        ])
        return actual_count < requirement.required_count

    @api.model
    def _check_requirement(self, requirement):
        if not requirement or requirement.schedule_id.state != 'published':
            raise ValidationError(_('Deployments require a published destination requirement.'))
        if requirement.date_start <= fields.Datetime.now():
            raise ValidationError(_('Deployments can only be requested for a future shift.'))
        if not self._requirement_has_shortage(requirement):
            raise ValidationError(_('The destination requirement is no longer understaffed.'))

    @api.model_create_multi
    def create(self, vals_list):
        deployments = []
        for incoming_vals in vals_list:
            vals = dict(incoming_vals)
            if set(vals) - {'requirement_id', 'reason'}:
                raise AccessError(_('Only a destination requirement and reason can be supplied.'))
            requirement = self.env['staff.schedule.requirement'].sudo().browse(
                vals.get('requirement_id')).exists()
            if not requirement:
                raise ValidationError(_('Select an understaffed destination requirement.'))
            if not self._user_can_manage_branch(requirement.branch_id):
                raise AccessError(_('Only the destination branch manager can request a deployment.'))
            self._check_requirement(requirement)
            vals.update({
                'employee_id': False,
                'source_branch_id': False,
                'requested_by': self.env.user.id,
                'state': 'requested',
            })
            deployments.append(vals)
        return super().create(deployments)

    def write(self, vals):
        if set(vals) - {'employee_id', 'reason'}:
            raise AccessError(_('Use the approval actions to change a deployment request status.'))
        for deployment in self:
            if not self._user_can_manage_branch(deployment.branch_id):
                raise AccessError(_('Only the destination branch manager can update this request.'))
            if deployment.state != 'requested':
                raise UserError(_('Only deployment requests awaiting approval can be changed.'))
            if 'employee_id' in vals:
                employee = self.env['hr.employee'].sudo().browse(vals['employee_id']).exists()
                if employee and employee not in deployment._get_recommended_employees():
                    raise ValidationError(_('Select an employee from the current recommendations.'))
                vals = dict(vals, source_branch_id=employee.branch_id.id if employee else False)
        return super().write(vals)

    def _compute_recommended_employee_ids(self):
        public_employees = self.env['hr.employee.public'].sudo()
        for deployment in self:
            employees = deployment.sudo()._get_recommended_employees()
            deployment.recommended_employee_ids = public_employees.browse(employees.ids)

    def _get_recommended_employees(self):
        self.ensure_one()
        requirement = self.requirement_id.sudo().exists()
        if (self.state != 'requested' or not requirement
                or not self._requirement_has_shortage(requirement)):
            return self.env['hr.employee'].sudo()
        return get_available_employees(
            self.env, requirement, exclude_branch=True)

    def action_approve(self):
        for deployment in self:
            if not self._user_can_manage_branch(deployment.branch_id):
                raise AccessError(_('Only the destination branch manager can approve this deployment.'))
            if deployment.state != 'requested':
                raise UserError(_('Only deployment requests awaiting approval can be approved.'))
            if not deployment.employee_id:
                raise ValidationError(_('Choose an available employee before approval.'))

            requirement = deployment.requirement_id.sudo()
            self.env.cr.execute(
                'SELECT id FROM staff_schedule_requirement WHERE id = %s FOR UPDATE',
                (requirement.id,),
            )
            self.env.cr.execute(
                'SELECT id FROM hr_employee WHERE id = %s FOR UPDATE',
                (deployment.employee_id.id,),
            )
            requirement.invalidate_recordset(['actual_count', 'shortage_count'])
            self._check_requirement(requirement)

            employee = self.env['hr.employee'].sudo().browse(
                deployment.employee_id.id).exists()
            if (not employee or employee.branch_id != deployment.source_branch_id
                    or employee not in deployment.sudo()._get_recommended_employees()):
                raise ValidationError(_(
                    'The selected employee is no longer available from the recorded home branch.'))

            shift = self.env['staff.schedule.line'].sudo()._create_deployment_shift(
                deployment.sudo())
            super(StaffBranchDeployment, deployment.sudo()).write({
                'state': 'approved',
                'schedule_line_id': shift.id,
                'approved_by': self.env.user.id,
                'approved_on': fields.Datetime.now(),
            })
        return True

    def action_reject(self):
        for deployment in self:
            if not self._user_can_manage_branch(deployment.branch_id):
                raise AccessError(_('Only the destination branch manager can reject this deployment.'))
            if deployment.state != 'requested':
                raise UserError(_('Only deployment requests awaiting approval can be rejected.'))
            super(StaffBranchDeployment, deployment.sudo()).write({
                'state': 'rejected',
                'rejected_by': self.env.user.id,
                'rejected_on': fields.Datetime.now(),
            })
        return True
