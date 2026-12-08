# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .staff_eligibility import get_available_employees


class StaffReplacementRequest(models.Model):
    _name = 'staff.replacement.request'
    _description = 'Emergency Staff Replacement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(string='Replacement', compute='_compute_name', store=True)
    shift_id = fields.Many2one(
        'staff.schedule.line', string='Shift to Cover', required=True, readonly=True,
        ondelete='restrict', check_company=True, tracking=True)
    unavailable_employee_id = fields.Many2one(
        'hr.employee.public', string='Unavailable Employee', required=True, readonly=True)
    replacement_employee_id = fields.Many2one(
        'hr.employee.public', string='Replacement Employee', check_company=True, tracking=True)
    recommended_employee_ids = fields.Many2many(
        'hr.employee.public', string='Recommended Employees',
        compute='_compute_recommended_employee_ids', compute_sudo=True)
    branch_id = fields.Many2one(
        'staff.branch', related='shift_id.branch_id', store=True, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', related='shift_id.company_id', store=True, readonly=True)
    job_id = fields.Many2one(
        'hr.job', related='shift_id.job_id', store=True, readonly=True)
    date_start = fields.Datetime(related='shift_id.date_start', store=True, readonly=True)
    date_end = fields.Datetime(related='shift_id.date_end', store=True, readonly=True)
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

    @api.depends('shift_id.employee_id.name', 'branch_id.name', 'date_start')
    def _compute_name(self):
        for request in self:
            request.name = _(
                'Replacement for %(employee)s - %(branch)s - %(date)s',
                employee=request.shift_id.employee_id.name or _('New'),
                branch=request.branch_id.name or _('New'),
                date=request.date_start or '',
            )

    @api.model
    def _user_can_manage_branch(self, branch):
        if not self.env.user.has_group('staff_management.group_staff_manager'):
            return False
        return (
            self.env.user.has_group('staff_management.group_staff_admin')
            or branch.manager_user_id == self.env.user
        )

    @api.model_create_multi
    def create(self, vals_list):
        requests = []
        for incoming_vals in vals_list:
            vals = dict(incoming_vals)
            if set(vals) - {'shift_id', 'reason'}:
                raise AccessError(_('Only a shift and reason can be supplied for a replacement request.'))
            shift = self.env['staff.schedule.line'].sudo().browse(
                vals.get('shift_id')).exists()
            if not shift:
                raise ValidationError(_('Select a scheduled shift to cover.'))
            if not self._user_can_manage_branch(shift.branch_id):
                raise AccessError(_('Only the branch manager can request a replacement.'))
            if shift.schedule_id.state != 'published':
                raise ValidationError(_('Replacement requests require a published schedule.'))
            if shift.date_start <= fields.Datetime.now():
                raise ValidationError(_('A replacement can only be requested for a future shift.'))
            vals.update({
                'unavailable_employee_id': shift.employee_id.id,
                'requested_by': self.env.user.id,
                'replacement_employee_id': False,
                'state': 'requested',
            })
            requests.append(vals)
        return super().create(requests)

    def write(self, vals):
        if set(vals) - {'replacement_employee_id', 'reason'}:
            raise AccessError(_('Use the approval actions to change a replacement request status.'))
        for request in self:
            if not self._user_can_manage_branch(request.branch_id):
                raise AccessError(_('Only the branch manager can update this replacement request.'))
            if request.state != 'requested':
                raise UserError(_('Only replacement requests awaiting approval can be changed.'))
            if vals.get('replacement_employee_id'):
                replacement = self.env['hr.employee'].sudo().browse(
                    vals['replacement_employee_id']).exists()
                if replacement not in request._get_recommended_employees():
                    raise ValidationError(_('Select an employee from the current recommendations.'))
        return super().write(vals)

    def _compute_recommended_employee_ids(self):
        public_employees = self.env['hr.employee.public'].sudo()
        for request in self:
            employees = request.sudo()._get_recommended_employees()
            request.recommended_employee_ids = public_employees.browse(employees.ids)

    def _get_recommended_employees(self):
        self.ensure_one()
        shift = self.shift_id.sudo().exists()
        if not shift or self.state != 'requested':
            return self.env['hr.employee'].sudo()
        return get_available_employees(
            self.env, shift, exclude_employee_ids=[shift.employee_id.id])

    def action_approve(self):
        for request in self:
            if not self._user_can_manage_branch(request.branch_id):
                raise AccessError(_('Only the branch manager can approve this replacement.'))
            if request.state != 'requested':
                raise UserError(_('Only replacement requests awaiting approval can be approved.'))
            if not request.replacement_employee_id:
                raise ValidationError(_('Choose a recommended replacement before approval.'))

            replacement_id = request.replacement_employee_id.id
            self.env.cr.execute(
                'SELECT id FROM hr_employee WHERE id = %s FOR UPDATE',
                (replacement_id,),
            )
            replacement = self.env['hr.employee'].sudo().browse(replacement_id).exists()
            if replacement not in request.sudo()._get_recommended_employees():
                raise ValidationError(_(
                    'The selected employee is no longer available. Review the recommendations again.'))

            shift = request.shift_id.sudo()
            if shift.employee_id.id != request.unavailable_employee_id.id:
                raise UserError(_('The shift assignment changed after this request was created.'))

            shift.flush_recordset(['employee_id', 'write_date', 'write_uid'])
            self.env.cr.execute(
                'UPDATE staff_schedule_line '
                'SET employee_id = %s, write_date = %s, write_uid = %s '
                'WHERE id = %s AND employee_id = %s',
                (
                    replacement.id,
                    fields.Datetime.now(),
                    self.env.uid,
                    shift.id,
                    request.unavailable_employee_id.id,
                ),
            )
            if self.env.cr.rowcount != 1:
                raise UserError(_('The scheduled shift could not be reassigned.'))
            shift.invalidate_recordset(['employee_id', 'write_date', 'write_uid'])
            shift.modified(['employee_id'])

            request_sudo = request.sudo()
            super(StaffReplacementRequest, request_sudo).write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_on': fields.Datetime.now(),
            })
        return True

    def action_reject(self):
        for request in self:
            if not self._user_can_manage_branch(request.branch_id):
                raise AccessError(_('Only the branch manager can reject this replacement.'))
            if request.state != 'requested':
                raise UserError(_('Only replacement requests awaiting approval can be rejected.'))
            super(StaffReplacementRequest, request.sudo()).write({
                'state': 'rejected',
                'rejected_by': self.env.user.id,
                'rejected_on': fields.Datetime.now(),
            })
        return True
