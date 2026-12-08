# -*- coding: utf-8 -*-
import pytz

from odoo import fields


def get_available_employees(env, target, exclude_employee_ids=None, exclude_branch=False):
    target = target.sudo()
    employees = env['hr.employee'].sudo()
    if not target or not target.branch_id or not target.job_id or not target.date_start or not target.date_end:
        return employees

    domain = [
        ('active', '=', True),
        ('company_id', '=', target.company_id.id),
        ('branch_id', '!=', False),
        ('job_id', '=', target.job_id.id),
    ]
    if exclude_employee_ids:
        domain.append(('id', 'not in', list(exclude_employee_ids)))
    if exclude_branch:
        domain.append(('branch_id', '!=', target.branch_id.id))

    candidates = employees.search(domain)
    eligible = candidates.filtered(
        lambda employee: employee_is_available(env, employee, target))
    ordered_ids = sorted(
        eligible.ids,
        key=lambda employee_id: (
            employees.browse(employee_id).branch_id != target.branch_id,
            employees.browse(employee_id).name.casefold(),
        ),
    )
    return employees.browse(ordered_ids)


def employee_is_available(env, employee, target):
    if not _employee_meets_job_skills(employee, target.job_id):
        return False

    schedule_lines = env['staff.schedule.line'].sudo()
    if schedule_lines.search_count([
        ('employee_id', '=', employee.id),
        ('date_start', '<', target.date_end),
        ('date_end', '>', target.date_start),
    ]):
        return False

    if env['hr.leave'].sudo().search_count([
        ('employee_id', '=', employee.id),
        ('state', '=', 'validate'),
        ('date_from', '<', target.date_end),
        ('date_to', '>', target.date_start),
    ]):
        return False

    if not _fits_working_hours(employee, target):
        return False
    if not _fits_weekly_hours(employee, target, schedule_lines):
        return False
    return _home_branch_has_surplus(env, employee, target)


def _employee_meets_job_skills(employee, job):
    today = fields.Date.context_today(employee)
    employee_skills = employee.current_employee_skill_ids
    for required_skill in job.current_job_skill_ids:
        matching_skills = employee_skills.filtered(
            lambda skill: skill.skill_id == required_skill.skill_id
            and skill.skill_level_id.level_progress >= required_skill.skill_level_id.level_progress
            and (not skill.valid_from or skill.valid_from <= today)
            and (not skill.valid_to or skill.valid_to >= today)
        )
        if not matching_skills:
            return False
    return True


def _fits_working_hours(employee, target):
    calendar = employee.resource_calendar_id
    if not calendar:
        return False

    start = fields.Datetime.to_datetime(target.date_start)
    end = fields.Datetime.to_datetime(target.date_end)
    if not start.tzinfo:
        start = pytz.UTC.localize(start)
    if not end.tzinfo:
        end = pytz.UTC.localize(end)
    timezone = pytz.timezone(employee.tz or 'UTC')
    local_start = start.astimezone(timezone)
    local_end = end.astimezone(timezone)

    attendance_lines = calendar.attendance_ids
    duration = _target_duration(target)
    if calendar._is_flexible() or (
            attendance_lines and all(attendance_lines.mapped('duration_based'))):
        maximum_per_day = calendar.hours_per_day
        days_spanned = (local_end.date() - local_start.date()).days + 1
        return (
            not maximum_per_day
            or duration <= maximum_per_day * days_spanned + 0.01
        )

    intervals = calendar._attendance_intervals_batch(
        local_start, local_end).get(False, [])
    start_is_working = any(
        interval_start <= local_start < interval_end
        for interval_start, interval_end, _attendance in intervals
    )
    end_is_working = any(
        interval_start < local_end <= interval_end
        for interval_start, interval_end, _attendance in intervals
    )
    return start_is_working and end_is_working


def _fits_weekly_hours(employee, target, schedule_lines):
    weekly_limit = employee.resource_calendar_id.hours_per_week
    if not weekly_limit:
        return True
    assigned_hours = sum(schedule_lines.search([
        ('employee_id', '=', employee.id),
        ('schedule_id.week_start', '=', target.schedule_id.week_start),
    ]).mapped('duration'))
    return assigned_hours + _target_duration(target) <= weekly_limit + 0.01


def _home_branch_has_surplus(env, employee, target):
    if employee.branch_id == target.branch_id:
        return True
    requirements = env['staff.schedule.requirement'].sudo().search([
        ('branch_id', '=', employee.branch_id.id),
        ('week_start', '=', target.schedule_id.week_start),
        ('job_id', '=', target.job_id.id),
        ('schedule_id.state', '=', 'published'),
        ('date_start', '<=', target.date_start),
        ('date_end', '>=', target.date_end),
    ])
    for requirement in requirements:
        actual_count = env['staff.schedule.line'].sudo().search_count([
            ('schedule_id', '=', requirement.schedule_id.id),
            ('job_id', '=', requirement.job_id.id),
            ('date_start', '<=', requirement.date_start),
            ('date_end', '>=', requirement.date_end),
        ])
        if actual_count > requirement.required_count:
            return True
    return False


def _target_duration(target):
    if 'duration' in target._fields:
        return target.duration
    return (target.date_end - target.date_start).total_seconds() / 3600
