# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AttendanceMonitor(models.Model):
    _name = 'attendance.monitor'
    _description = 'Attendance Monitor Record'
    _order = 'attendance_date desc, employee_id'
    _rec_name = 'name'

    name = fields.Char(compute='_compute_name', store=True)
    employee_id = fields.Many2one(
        'hr.employee', required=True, index=True, ondelete='cascade')
    attendance_date = fields.Date(
        required=True, default=fields.Date.context_today, index=True)
    shift_start = fields.Datetime()
    shift_end = fields.Datetime()
    grace_minutes = fields.Integer(default=10, required=True)
    required_hours = fields.Float(default=8.0, required=True)
    half_day_hours = fields.Float(default=4.0, required=True)
    check_in = fields.Datetime(readonly=True)
    check_out = fields.Datetime(readonly=True)
    state = fields.Selection([
        ('draft', 'Not Started'),
        ('in_progress', 'Checked In'),
        ('on_break', 'On Break'),
        ('done', 'Checked Out'),
    ], default='draft', required=True, readonly=True, copy=False, index=True)
    break_ids = fields.One2many(
        'attendance.monitor.break', 'attendance_id', string='Breaks')
    break_hours = fields.Float(
        compute='_compute_time_metrics', digits=(16, 2))
    worked_hours = fields.Float(
        compute='_compute_time_metrics', digits=(16, 2))
    late_minutes = fields.Float(
        compute='_compute_time_metrics', digits=(16, 2))
    early_departure_minutes = fields.Float(
        compute='_compute_time_metrics', digits=(16, 2))
    overtime_hours = fields.Float(
        compute='_compute_time_metrics', digits=(16, 2))
    attendance_status = fields.Selection([
        ('not_started', 'Not Started'),
        ('in_progress', 'In Progress'),
        ('on_break', 'On Break'),
        ('present', 'Present'),
        ('late', 'Late'),
        ('half_day', 'Half Day'),
        ('short_day', 'Below Half Day'),
    ], compute='_compute_time_metrics', store=True)

    _sql_constraints = [
        (
            'employee_attendance_date_unique',
            'unique(employee_id, attendance_date)',
            'Only one attendance record per employee per day is allowed.',
        ),
    ]

    @api.depends('employee_id.name', 'attendance_date')
    def _compute_name(self):
        for record in self:
            if record.employee_id and record.attendance_date:
                record.name = '%s - %s' % (
                    record.employee_id.name, record.attendance_date)
            else:
                record.name = _('New Attendance')

    @api.depends(
        'state', 'check_in', 'check_out', 'shift_start', 'shift_end',
        'grace_minutes', 'required_hours', 'half_day_hours',
        'break_ids.start_datetime', 'break_ids.end_datetime',
    )
    def _compute_time_metrics(self):
        now = fields.Datetime.now()
        for record in self:
            end = record.check_out or now
            break_seconds = 0.0
            if record.check_in:
                for break_record in record.break_ids:
                    break_start = max(
                        record.check_in, break_record.start_datetime)
                    break_end = min(
                        end, break_record.end_datetime or now)
                    if break_end > break_start:
                        break_seconds += (
                            break_end - break_start).total_seconds()
                elapsed_seconds = max(
                    0.0, (end - record.check_in).total_seconds())
                record.break_hours = round(break_seconds / 3600, 2)
                record.worked_hours = round(
                    max(0.0, elapsed_seconds - break_seconds) / 3600, 2)
            else:
                record.break_hours = 0.0
                record.worked_hours = 0.0

            record.late_minutes = 0.0
            if record.check_in and record.shift_start:
                late_seconds = (
                    record.check_in - record.shift_start).total_seconds()
                record.late_minutes = round(
                    max(0.0, late_seconds / 60 - record.grace_minutes), 2)

            record.early_departure_minutes = 0.0
            if record.check_out and record.shift_end:
                early_seconds = (
                    record.shift_end - record.check_out).total_seconds()
                record.early_departure_minutes = round(
                    max(0.0, early_seconds / 60), 2)

            record.overtime_hours = round(
                max(0.0, record.worked_hours - record.required_hours), 2)
            if record.state == 'draft':
                record.attendance_status = 'not_started'
            elif record.state == 'in_progress':
                record.attendance_status = 'in_progress'
            elif record.state == 'on_break':
                record.attendance_status = 'on_break'
            elif record.worked_hours < record.half_day_hours:
                record.attendance_status = 'short_day'
            elif record.worked_hours < record.required_hours:
                record.attendance_status = 'half_day'
            elif record.late_minutes:
                record.attendance_status = 'late'
            else:
                record.attendance_status = 'present'

    @api.constrains(
        'shift_start', 'shift_end', 'grace_minutes',
        'required_hours', 'half_day_hours',
    )
    def _check_policy_values(self):
        for record in self:
            if record.shift_start and record.shift_end:
                if record.shift_end <= record.shift_start:
                    raise ValidationError(
                        _('Shift end must be later than shift start.'))
            if record.grace_minutes < 0:
                raise ValidationError(_('Grace minutes cannot be negative.'))
            if record.required_hours <= 0:
                raise ValidationError(
                    _('Required hours must be greater than zero.'))
            if record.half_day_hours < 0:
                raise ValidationError(_('Half-day hours cannot be negative.'))
            if record.half_day_hours > record.required_hours:
                raise ValidationError(
                    _('Half-day hours cannot exceed required hours.'))

    @api.constrains('check_in', 'check_out')
    def _check_attendance_times(self):
        for record in self:
            if (record.check_in and record.check_out
                    and record.check_out <= record.check_in):
                raise ValidationError(
                    _('Check-out must be later than check-in.'))

    def action_check_in(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('This attendance record has already started.'))
            record.write({
                'check_in': fields.Datetime.now(),
                'state': 'in_progress',
            })
        return True

    def action_start_break(self):
        for record in self:
            if record.state != 'in_progress':
                raise UserError(_('Check in before starting a break.'))
            self.env['attendance.monitor.break'].create({
                'attendance_id': record.id,
                'start_datetime': fields.Datetime.now(),
            })
            record.state = 'on_break'
        return True

    def action_end_break(self):
        for record in self:
            if record.state != 'on_break':
                raise UserError(_('There is no active break to end.'))
            active_break = record.break_ids.filtered(
                lambda break_record: not break_record.end_datetime)
            if len(active_break) != 1:
                raise UserError(_('The active break could not be found.'))
            active_break.end_datetime = fields.Datetime.now()
            record.state = 'in_progress'
        return True

    def action_check_out(self):
        for record in self:
            if record.state == 'on_break':
                raise UserError(_('End the active break before checking out.'))
            if record.state != 'in_progress':
                raise UserError(_('Check in before checking out.'))
            record.write({
                'check_out': fields.Datetime.now(),
                'state': 'done',
            })
        return True


class AttendanceMonitorBreak(models.Model):
    _name = 'attendance.monitor.break'
    _description = 'Attendance Monitor Break'
    _order = 'start_datetime'

    attendance_id = fields.Many2one(
        'attendance.monitor', required=True, ondelete='cascade', index=True)
    start_datetime = fields.Datetime(required=True)
    end_datetime = fields.Datetime()
    duration_hours = fields.Float(
        compute='_compute_duration_hours', digits=(16, 2))

    @api.depends('start_datetime', 'end_datetime')
    def _compute_duration_hours(self):
        now = fields.Datetime.now()
        for break_record in self:
            end = break_record.end_datetime or now
            seconds = max(
                0.0, (end - break_record.start_datetime).total_seconds())
            break_record.duration_hours = round(seconds / 3600, 2)

    @api.constrains('start_datetime', 'end_datetime')
    def _check_break_times(self):
        for break_record in self:
            if (break_record.end_datetime
                    and break_record.end_datetime <= break_record.start_datetime):
                raise ValidationError(
                    _('Break end must be later than break start.'))
            attendance = break_record.attendance_id
            if attendance.check_in and (
                    break_record.start_datetime < attendance.check_in):
                raise ValidationError(
                    _('A break cannot start before check-in.'))
            if (attendance.check_out and break_record.end_datetime
                    and break_record.end_datetime > attendance.check_out):
                raise ValidationError(
                    _('A break cannot end after check-out.'))
