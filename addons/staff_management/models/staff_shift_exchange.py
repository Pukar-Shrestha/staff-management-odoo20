# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class StaffShiftExchange(models.Model):
    _name = 'staff.shift.exchange'
    _description = 'Staff Shift Exchange'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(string='Exchange', compute='_compute_name', store=True)
    requester_user_id = fields.Many2one(
        'res.users', string='Requested By', required=True, readonly=True, index=True)
    requester_employee_id = fields.Many2one(
        'hr.employee.public', string='Requesting Employee', required=True, readonly=True)
    requester_shift_id = fields.Many2one(
        'staff.schedule.line', string='My Shift', required=True, ondelete='restrict',
        check_company=True)
    requester_shift_start = fields.Datetime(
        related='requester_shift_id.date_start', store=True, readonly=True)
    requester_shift_end = fields.Datetime(
        related='requester_shift_id.date_end', store=True, readonly=True)
    requester_employee_name = fields.Char(
        related='requester_employee_id.name', store=True, readonly=True)
    target_employee_id = fields.Many2one(
        'hr.employee.public', string='Exchange With', required=True, tracking=True,
        check_company=True)
    target_shift_id = fields.Many2one(
        'staff.schedule.line', string='Their Shift', ondelete='restrict',
        check_company=True, tracking=True)
    branch_id = fields.Many2one(
        'staff.branch', related='requester_shift_id.branch_id',
        store=True, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', related='requester_shift_id.company_id', store=True, readonly=True)
    job_id = fields.Many2one(
        'hr.job', related='requester_shift_id.job_id', store=True, readonly=True)
    state = fields.Selection(
        [
            ('requested', 'Requested'),
            ('accepted', 'Accepted'),
            ('rejected', 'Rejected'),
            ('approved', 'Approved'),
        ],
        string='Status', default='requested', required=True, tracking=True, index=True)
    accepted_by = fields.Many2one('res.users', string='Accepted By', readonly=True)
    accepted_on = fields.Datetime(string='Accepted On', readonly=True)
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True)
    approved_on = fields.Datetime(string='Approved On', readonly=True)
    rejected_by = fields.Many2one('res.users', string='Rejected By', readonly=True)
    rejection_reason = fields.Char(string='Reason')

    @api.depends(
        'requester_employee_name', 'target_employee_id.name',
        'branch_id.name', 'requester_shift_start')
    def _compute_name(self):
        for exchange in self:
            exchange.name = _(
                '%(requester)s with %(target)s - %(branch)s - %(date)s',
                requester=exchange.requester_employee_name or _('New'),
                target=exchange.target_employee_id.name or _('New'),
                branch=exchange.branch_id.name or _('New'),
                date=exchange.requester_shift_start or '',
            )

    @api.model_create_multi
    def create(self, vals_list):
        prepared_vals = []
        for incoming_vals in vals_list:
            vals = dict(incoming_vals)
            requester_shift = self.env['staff.schedule.line'].browse(
                vals.get('requester_shift_id')).exists()
            target_employee = self.env['hr.employee.public'].browse(
                vals.get('target_employee_id')).exists()
            self._check_requester_shift(requester_shift, target_employee, self.env.user)
            vals.update({
                'requester_user_id': self.env.user.id,
                'requester_employee_id': requester_shift.employee_id.id,
                'state': 'requested',
                'target_shift_id': False,
            })
            prepared_vals.append(vals)
        return super().create(prepared_vals)

    def write(self, vals):
        if set(vals) != {'target_shift_id'}:
            raise AccessError(_('Use the exchange actions to change the request status.'))
        for exchange in self:
            if (exchange.state != 'requested'
                    or exchange.target_employee_id.user_id != self.env.user):
                raise AccessError(_('Only the receiving employee can select their shift.'))
            if vals['target_shift_id']:
                target_shift = self.env['staff.schedule.line'].browse(
                    vals['target_shift_id']).exists()
                exchange.sudo()._check_target_shift(target_shift)
                exchange.sudo()._check_no_active_exchange(
                    exchange.requester_shift_id | target_shift)
        return super().write(vals)

    def _check_requester_shift(self, shift, target_employee, requester_user):
        if not shift or not target_employee:
            raise ValidationError(_('Select your shift and the employee you want to exchange with.'))
        target_employee = self.env['hr.employee'].sudo().browse(target_employee.id).exists()
        if not target_employee:
            raise ValidationError(_('Select your shift and the employee you want to exchange with.'))
        shift = shift.sudo()
        if shift.employee_id.user_id != requester_user:
            raise AccessError(_('You can only request an exchange for your own shift.'))
        if shift.schedule_id.state != 'published':
            raise ValidationError(_('Shift exchanges require published schedules.'))
        if shift.date_start <= fields.Datetime.now():
            raise ValidationError(_('Shift exchanges can only be requested for future shifts.'))
        if not target_employee.user_id or target_employee.user_id == requester_user:
            raise ValidationError(_('Choose another employee with an active user account.'))
        if target_employee.branch_id != shift.branch_id:
            raise ValidationError(_('Shift exchanges must be within the same branch.'))
        if not shift.job_id or target_employee.job_id != shift.job_id:
            raise ValidationError(_('Shift exchanges must be for the same job position.'))
        if shift.employee_id.job_id != shift.job_id:
            raise ValidationError(_('Your employee job position must match the shift position.'))
        self.sudo()._check_no_active_exchange(shift)

    def _check_target_shift(self, target_shift):
        self.ensure_one()
        if not target_shift:
            raise ValidationError(_('Select a shift to offer in exchange.'))
        target_shift = target_shift.sudo()
        if target_shift.employee_id.id != self.target_employee_id.id:
            raise ValidationError(_('The selected shift must belong to the receiving employee.'))
        if target_shift.schedule_id.state != 'published':
            raise ValidationError(_('Shift exchanges require published schedules.'))
        if target_shift.date_start <= fields.Datetime.now():
            raise ValidationError(_('Shift exchanges can only be requested for future shifts.'))
        if target_shift.branch_id != self.branch_id:
            raise ValidationError(_('Shift exchanges must be within the same branch.'))
        if target_shift.job_id != self.job_id:
            raise ValidationError(_('Shift exchanges must be for the same job position.'))
        if target_shift.employee_id.job_id != self.job_id:
            raise ValidationError(_('The receiving employee job position must match the shift.'))

    def _check_no_active_exchange(self, shifts):
        shift_ids = shifts.ids
        if not shift_ids:
            return
        exchange = self.env['staff.shift.exchange'].sudo().search([
            ('id', 'not in', self.ids),
            ('state', 'in', ['requested', 'accepted']),
            '|',
            ('requester_shift_id', 'in', shift_ids),
            ('target_shift_id', 'in', shift_ids),
        ], limit=1)
        if exchange:
            raise ValidationError(_('One of these shifts already has a pending exchange request.'))

    def action_accept(self):
        for exchange in self:
            if exchange.target_employee_id.user_id != self.env.user:
                raise AccessError(_('Only the receiving employee can accept this request.'))
            if exchange.state != 'requested':
                raise UserError(_('Only requested exchanges can be accepted.'))
            exchange_sudo = exchange.sudo()
            target_shift = exchange_sudo.target_shift_id
            exchange_sudo._check_target_shift(target_shift)
            exchange_sudo._check_no_active_exchange(
                exchange_sudo.requester_shift_id | target_shift)
            super(StaffShiftExchange, exchange_sudo).write({
                'state': 'accepted',
                'accepted_by': self.env.user.id,
                'accepted_on': fields.Datetime.now(),
            })
        return True

    def action_reject(self):
        for exchange in self:
            is_receiver = exchange.target_employee_id.user_id == self.env.user
            is_branch_manager = exchange._is_branch_manager()
            if not (is_receiver or is_branch_manager):
                raise AccessError(_('Only the receiving employee or branch manager can reject.'))
            if exchange.state not in ('requested', 'accepted'):
                raise UserError(_('This exchange can no longer be rejected.'))
            exchange_sudo = exchange.sudo()
            super(StaffShiftExchange, exchange_sudo).write({
                'state': 'rejected',
                'rejected_by': self.env.user.id,
            })
        return True

    def action_approve(self):
        for exchange in self:
            if not exchange._is_branch_manager():
                raise AccessError(_('Only this branch manager can approve the exchange.'))
            if exchange.state != 'accepted':
                raise UserError(_('Only accepted exchanges can be approved.'))
            exchange_sudo = exchange.sudo()
            source_shift = exchange_sudo.requester_shift_id
            target_shift = exchange_sudo.target_shift_id
            exchange_sudo._check_requester_shift(
                source_shift, exchange_sudo.target_employee_id, exchange_sudo.requester_user_id)
            exchange_sudo._check_target_shift(target_shift)
            exchange_sudo._check_no_active_exchange(source_shift | target_shift)
            exchange_sudo._check_shift_availability(source_shift, target_shift)
            exchange_sudo._swap_shift_employees(source_shift, target_shift)
            super(StaffShiftExchange, exchange_sudo).write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_on': fields.Datetime.now(),
            })
        return True

    def _is_branch_manager(self):
        self.ensure_one()
        if not self.env.user.has_group('staff_management.group_staff_manager'):
            return False
        return (
            self.env.user.has_group('staff_management.group_staff_admin')
            or self.branch_id.manager_user_id == self.env.user
        )

    def _check_shift_availability(self, source_shift, target_shift):
        line_model = self.env['staff.schedule.line'].sudo()
        excluded_ids = [source_shift.id, target_shift.id]
        for employee, shift in (
                (source_shift.employee_id, target_shift),
                (target_shift.employee_id, source_shift)):
            overlapping_shift = line_model.search([
                ('id', 'not in', excluded_ids),
                ('employee_id', '=', employee.id),
                ('date_start', '<', shift.date_end),
                ('date_end', '>', shift.date_start),
            ], limit=1)
            if overlapping_shift:
                raise ValidationError(_(
                    '%(employee)s already has another shift during the proposed exchange.',
                    employee=employee.name,
                ))
            approved_leave = self.env['hr.leave'].sudo().search([
                ('employee_id', '=', employee.id),
                ('state', '=', 'validate'),
                ('date_from', '<', shift.date_end),
                ('date_to', '>', shift.date_start),
            ], limit=1)
            if approved_leave:
                raise ValidationError(_(
                    '%(employee)s has approved time off during the proposed exchange.',
                    employee=employee.name,
                ))

    def _swap_shift_employees(self, source_shift, target_shift):
        lines = (source_shift | target_shift).sudo()
        requester_employee_id = source_shift.employee_id.id
        target_employee_id = target_shift.employee_id.id
        now = fields.Datetime.now()
        lines.flush_recordset(['employee_id', 'write_date', 'write_uid'])

        # Update both rows atomically to avoid transient overlap failures during a swap.
        self.env.cr.execute("""
            UPDATE staff_schedule_line
               SET employee_id = CASE id
                       WHEN %s THEN %s
                       WHEN %s THEN %s
                   END,
                   write_date = %s,
                   write_uid = %s
             WHERE id IN (%s, %s)
        """, (
            source_shift.id, target_employee_id,
            target_shift.id, requester_employee_id,
            now, self.env.uid,
            source_shift.id, target_shift.id,
        ))
        if self.env.cr.rowcount != 2:
            raise UserError(_('The scheduled shifts could not be updated.'))
        lines.invalidate_recordset(['employee_id', 'write_date', 'write_uid'])
        lines.modified(['employee_id'])
