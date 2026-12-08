# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestStaffBranchFoundation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.work_location = cls.env['hr.work.location'].search([], limit=1)
        if not cls.work_location:
            cls.work_location = cls.env['hr.work.location'].create({
                'name': 'Main Office',
                'location_type': 'office',
                'company_id': cls.company.id,
            })

        cls.user_employee = cls.env['res.users'].create({
            'name': 'Staff Test Employee',
            'login': 'staff_test_emp',
            'email': 'staff_test_emp@example.com',
            'group_ids': [(6, 0, [cls.env.ref('staff_management.group_staff_employee').id])],
        })
        cls.emp_employee = cls.env['hr.employee'].create({
            'name': 'Staff Test Employee',
            'user_id': cls.user_employee.id,
            'work_location_id': cls.work_location.id,
            'company_id': cls.company.id,
        })

        cls.user_manager = cls.env['res.users'].create({
            'name': 'Staff Test Manager',
            'login': 'staff_test_mgr',
            'email': 'staff_test_mgr@example.com',
            'group_ids': [(6, 0, [cls.env.ref('staff_management.group_staff_manager').id])],
        })
        cls.emp_manager = cls.env['hr.employee'].create({
            'name': 'Staff Test Manager',
            'user_id': cls.user_manager.id,
            'work_location_id': cls.work_location.id,
            'company_id': cls.company.id,
        })

        cls.user_admin = cls.env['res.users'].create({
            'name': 'Staff Test Admin',
            'login': 'staff_test_admin',
            'email': 'staff_test_admin@example.com',
            'group_ids': [(6, 0, [cls.env.ref('staff_management.group_staff_admin').id])],
        })

        cls.branch_a = cls.env['staff.branch'].create({
            'name': 'Downtown Branch',
            'code': 'BR-DT',
            'manager_id': cls.emp_manager.id,
            'work_location_id': cls.work_location.id,
            'company_id': cls.company.id,
        })
        cls.branch_b = cls.env['staff.branch'].create({
            'name': 'Airport Branch',
            'code': 'BR-AP',
            'company_id': cls.company.id,
        })
        cls.job = cls.env['hr.job'].create({
            'name': 'Staff Test Position',
            'company_id': cls.company.id,
        })
        cls.user_manager_b = cls.env['res.users'].create({
            'name': 'Second Branch Manager',
            'login': 'staff_test_mgr_b',
            'email': 'staff_test_mgr_b@example.com',
            'group_ids': [(6, 0, [cls.env.ref('staff_management.group_staff_manager').id])],
        })
        cls.emp_manager_b = cls.env['hr.employee'].create({
            'name': 'Second Branch Manager',
            'user_id': cls.user_manager_b.id,
            'work_location_id': cls.work_location.id,
            'company_id': cls.company.id,
        })
        cls.branch_b.manager_id = cls.emp_manager_b
        cls.emp_employee.branch_id = cls.branch_a
        cls.emp_manager_b.branch_id = cls.branch_b

    def test_01_branch_unique_code_and_employee_assignment(self):
        """Branch code must be unique per company and employee count updates accurately."""
        with self.assertRaises(ValidationError):
            self.env['staff.branch'].create({
                'name': 'Duplicate Code Branch',
                'code': 'br-dt',
                'company_id': self.company.id,
            })

        self.emp_employee.branch_id = self.branch_a
        self.branch_a.invalidate_recordset(['employee_count'])
        self.assertEqual(self.branch_a.employee_count, 1)
        self.assertIn(self.emp_employee, self.branch_a.employee_ids)

    def test_02_public_employee_exposes_branch(self):
        """hr.employee.public exposes branch_id cleanly for non-HR users."""
        self.emp_employee.branch_id = self.branch_a
        pub_emp = self.env['hr.employee.public'].with_user(self.user_employee).browse(self.emp_employee.id)
        self.assertEqual(pub_emp.branch_id, self.branch_a)

        action_emp = self.branch_a.with_user(self.user_employee).action_open_employees()
        self.assertEqual(action_emp['res_model'], 'hr.employee.public')

        action_admin = self.branch_a.with_user(self.user_admin).action_open_employees()
        self.assertEqual(action_admin['res_model'], 'hr.employee')

    def test_03_role_security_employee_manager_admin(self):
        """Verify Employee, Branch Manager, and Administrator access rights on branches."""
        # Employee: read-only
        branches = self.env['staff.branch'].with_user(self.user_employee).search([])
        self.assertIn(self.branch_a, branches)
        with self.assertRaises(AccessError):
            self.branch_a.with_user(self.user_employee).write({'phone': '12345'})
        with self.assertRaises(AccessError):
            self.env['staff.branch'].with_user(self.user_employee).create({
                'name': 'Unauthorized', 'code': 'UNAUTH',
            })

        # Branch Manager: can edit managed branch, blocked on unmanaged branch
        self.branch_a.with_user(self.user_manager).write({'phone': '555-0101'})
        self.assertEqual(self.branch_a.phone, '555-0101')
        with self.assertRaises(AccessError):
            self.branch_b.with_user(self.user_manager).write({'phone': '555-0202'})
        with self.assertRaises(AccessError):
            self.env['staff.branch'].with_user(self.user_manager).create({
                'name': 'Mgr New', 'code': 'MGRNEW',
            })

        # Administrator: full CRUD
        branch_c = self.env['staff.branch'].with_user(self.user_admin).create({
            'name': 'Uptown Branch', 'code': 'BR-UP',
        })
        branch_c.with_user(self.user_admin).write({'phone': '555-0303'})
        self.assertEqual(branch_c.phone, '555-0303')
        branch_c.with_user(self.user_admin).unlink()

    def test_04_overlapping_shifts_are_rejected_across_branches(self):
        week_start = self.env['staff.schedule']._default_week_start()
        shift_start = datetime.combine(week_start, time(9))
        shift_end = datetime.combine(week_start, time(12))
        schedule_a = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
        })
        self.env['staff.schedule.line'].create({
            'schedule_id': schedule_a.id,
            'employee_id': self.emp_manager_b.id,
            'job_id': self.job.id,
            'date_start': fields.Datetime.to_string(shift_start),
            'date_end': fields.Datetime.to_string(shift_end),
        })

        schedule_b = self.env['staff.schedule'].with_user(self.user_manager_b).create({
            'branch_id': self.branch_b.id,
            'week_start': week_start,
        })
        with self.assertRaises(ValidationError):
            self.env['staff.schedule.line'].with_user(self.user_manager_b).create({
                'schedule_id': schedule_b.id,
                'employee_id': self.emp_manager_b.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(11))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(13))),
            })

    def test_05_published_schedule_is_locked(self):
        week_start = self.env['staff.schedule']._default_week_start()
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [(0, 0, {
                'employee_id': self.emp_employee.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(9))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(12))),
            })],
        })
        schedule.action_publish()
        self.assertEqual(schedule.state, 'published')
        with self.assertRaises(UserError):
            schedule.with_user(self.user_manager).write({'week_start': week_start})
        with self.assertRaises(UserError):
            schedule.line_ids.with_user(self.user_manager).write({
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(13))),
            })

    def test_06_shift_must_fit_the_schedule_week(self):
        week_start = self.env['staff.schedule']._default_week_start()
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
        })
        with self.assertRaises(ValidationError):
            self.env['staff.schedule.line'].create({
                'schedule_id': schedule.id,
                'employee_id': self.emp_employee.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(9))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start + timedelta(days=7), time(9))),
            })

    def test_07_employees_only_see_their_own_schedule_lines(self):
        week_start = self.env['staff.schedule']._default_week_start()
        start = fields.Datetime.to_string(datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(datetime.combine(week_start, time(12)))
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [
                (0, 0, {
                    'employee_id': self.emp_employee.id,
                    'job_id': self.job.id,
                    'date_start': start,
                    'date_end': end,
                }),
                (0, 0, {
                    'employee_id': self.emp_manager.id,
                    'job_id': self.job.id,
                    'date_start': start,
                    'date_end': end,
                }),
            ],
        })
        employee_schedule = self.env['staff.schedule'].with_user(
            self.user_employee).browse(schedule.id)
        self.assertTrue(employee_schedule.exists())
        visible_lines = self.env['staff.schedule.line'].with_user(
            self.user_employee).search([('schedule_id', '=', schedule.id)])
        self.assertEqual(visible_lines.employee_id, self.emp_employee)

    def test_08_manpower_status_tracks_full_shift_coverage(self):
        week_start = self.env['staff.schedule']._default_week_start()
        start = fields.Datetime.to_string(datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(datetime.combine(week_start, time(17)))
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [
                (0, 0, {
                    'employee_id': employee.id,
                    'job_id': self.job.id,
                    'date_start': start,
                    'date_end': end,
                })
                for employee in (self.emp_employee | self.emp_manager)
            ],
        })
        requirement = self.env['staff.schedule.requirement'].create({
            'schedule_id': schedule.id,
            'job_id': self.job.id,
            'date_start': start,
            'date_end': end,
            'required_count': 3,
        })

        self.assertEqual(requirement.actual_count, 2)
        self.assertEqual(requirement.shortage_count, 1)
        self.assertEqual(requirement.surplus_count, 0)
        self.assertEqual(requirement.staffing_status, 'understaffed')

        requirement.required_count = 2
        self.assertEqual(requirement.staffing_status, 'adequate')
        requirement.required_count = 1
        self.assertEqual(requirement.surplus_count, 1)
        self.assertEqual(requirement.staffing_status, 'overstaffed')

        schedule.line_ids[0].date_end = fields.Datetime.to_string(
            datetime.combine(week_start, time(16)))
        self.assertEqual(requirement.actual_count, 1)
        self.assertEqual(requirement.staffing_status, 'adequate')
        schedule.line_ids[1].date_end = fields.Datetime.to_string(
            datetime.combine(week_start, time(16)))
        self.assertEqual(requirement.actual_count, 0)
        self.assertEqual(requirement.staffing_status, 'understaffed')

    def test_09_partial_shift_does_not_cover_requirement(self):
        week_start = self.env['staff.schedule']._default_week_start()
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [(0, 0, {
                'employee_id': self.emp_employee.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(9))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(13))),
            })],
        })
        requirement = self.env['staff.schedule.requirement'].create({
            'schedule_id': schedule.id,
            'job_id': self.job.id,
            'date_start': fields.Datetime.to_string(
                datetime.combine(week_start, time(9))),
            'date_end': fields.Datetime.to_string(
                datetime.combine(week_start, time(17))),
            'required_count': 1,
        })
        self.assertEqual(requirement.actual_count, 0)
        self.assertEqual(requirement.staffing_status, 'understaffed')

    def test_10_manpower_requirement_validation_on_published_schedule(self):
        week_start = self.env['staff.schedule']._default_week_start()
        start = fields.Datetime.to_string(datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(datetime.combine(week_start, time(17)))
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [(0, 0, {
                'employee_id': self.emp_employee.id,
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
            })],
        })
        with self.assertRaises(ValidationError):
            self.env['staff.schedule.requirement'].create({
                'schedule_id': schedule.id,
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
                'required_count': 0,
            })

        requirement = self.env['staff.schedule.requirement'].create({
            'schedule_id': schedule.id,
            'job_id': self.job.id,
            'date_start': start,
            'date_end': end,
            'required_count': 1,
        })
        schedule.action_publish()
        requirement.write({'required_count': 2})
        self.assertEqual(requirement.required_count, 2)

    def test_11_manpower_requirements_are_branch_scoped(self):
        week_start = self.env['staff.schedule']._default_week_start()
        start = fields.Datetime.to_string(datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(datetime.combine(week_start, time(17)))
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_b.id,
            'week_start': week_start,
        })
        requirement = self.env['staff.schedule.requirement'].create({
            'schedule_id': schedule.id,
            'job_id': self.job.id,
            'date_start': start,
            'date_end': end,
            'required_count': 1,
        })
        with self.assertRaises(AccessError):
            requirement.with_user(self.user_manager).write({'required_count': 2})

    def _create_future_exchange_schedule(self, shift_specs):
        self.emp_employee.job_id = self.job
        self.emp_manager.branch_id = self.branch_a
        self.emp_manager.job_id = self.job
        week_start = self.env['staff.schedule']._default_week_start() + timedelta(days=7)
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
        })
        shifts = self.env['staff.schedule.line'].create([
            {
                'schedule_id': schedule.id,
                'employee_id': employee.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(start_hour))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(end_hour))),
            }
            for employee, start_hour, end_hour in shift_specs
        ])
        schedule.action_publish()
        return shifts

    def _create_shift_exchange(self, requester_shift):
        return self.env['staff.shift.exchange'].with_user(self.user_employee).create({
            'requester_shift_id': requester_shift.id,
            'target_employee_id': self.env['hr.employee.public'].browse(self.emp_manager.id).id,
        })

    def test_12_shift_exchange_requires_recipient_and_manager_approval(self):
        shifts = self._create_future_exchange_schedule([
            (self.emp_employee, 9, 12),
            (self.emp_manager, 13, 16),
        ])
        requester_shift = shifts.filtered(lambda shift: shift.employee_id == self.emp_employee)
        target_shift = shifts.filtered(lambda shift: shift.employee_id == self.emp_manager)
        self.assertEqual(requester_shift.branch_id, self.branch_a)
        self.assertEqual(self.emp_manager.branch_id, self.branch_a)
        exchange = self._create_shift_exchange(requester_shift)

        with self.assertRaises(AccessError):
            exchange.with_user(self.user_employee).write({'state': 'accepted'})
        exchange.with_user(self.user_manager).write({'target_shift_id': target_shift.id})
        exchange.with_user(self.user_manager).action_accept()
        exchange.invalidate_recordset(['state'])
        self.assertEqual(exchange.state, 'accepted')
        exchange.with_user(self.user_admin).action_approve()

        requester_shift.invalidate_recordset(['employee_id'])
        target_shift.invalidate_recordset(['employee_id'])
        exchange.invalidate_recordset()
        self.assertEqual(requester_shift.employee_id, self.emp_manager)
        self.assertEqual(target_shift.employee_id, self.emp_employee)
        self.assertEqual(exchange.state, 'approved')

    def test_13_shift_exchange_rejects_recipient_conflicts(self):
        shifts = self._create_future_exchange_schedule([
            (self.emp_employee, 9, 12),
            (self.emp_manager, 13, 16),
            (self.emp_employee, 13, 16),
        ])
        requester_shift = shifts.filtered(
            lambda shift: shift.employee_id == self.emp_employee
            and shift.date_start.hour == 9)
        target_shift = shifts.filtered(lambda shift: shift.employee_id == self.emp_manager)
        exchange = self._create_shift_exchange(requester_shift)
        exchange.with_user(self.user_manager).write({'target_shift_id': target_shift.id})
        exchange.with_user(self.user_manager).action_accept()

        with self.assertRaises(ValidationError):
            exchange.with_user(self.user_admin).action_approve()

        requester_shift.invalidate_recordset(['employee_id'])
        target_shift.invalidate_recordset(['employee_id'])
        exchange.invalidate_recordset()
        self.assertEqual(requester_shift.employee_id, self.emp_employee)
        self.assertEqual(target_shift.employee_id, self.emp_manager)
        self.assertEqual(exchange.state, 'accepted')

    def test_14_only_same_branch_and_position_exchange_is_allowed(self):
        requester_shift = self._create_future_exchange_schedule([
            (self.emp_employee, 9, 12),
        ])
        requester_shift = requester_shift[0]
        self.emp_manager_b.job_id = self.job
        with self.assertRaises(ValidationError):
            self.env['staff.shift.exchange'].with_user(self.user_employee).create({
                'requester_shift_id': requester_shift.id,
                'target_employee_id': self.env['hr.employee.public'].browse(
                    self.emp_manager_b.id).id,
            })

    def test_15_exchange_participants_only_see_related_published_shifts(self):
        receiver_user = self.env['res.users'].create({
            'name': 'Exchange Receiver',
            'login': 'staff_exchange_receiver',
            'email': 'staff_exchange_receiver@example.com',
            'group_ids': [(6, 0, [self.env.ref('staff_management.group_staff_employee').id])],
        })
        receiver_employee = self.env['hr.employee'].create({
            'name': 'Exchange Receiver',
            'user_id': receiver_user.id,
            'branch_id': self.branch_a.id,
            'job_id': self.job.id,
            'work_location_id': self.work_location.id,
            'company_id': self.company.id,
        })
        shifts = self._create_future_exchange_schedule([
            (self.emp_employee, 9, 12),
            (receiver_employee, 13, 16),
            (self.emp_manager, 17, 18),
        ])
        requester_shift = shifts.filtered(lambda shift: shift.employee_id == self.emp_employee)
        target_shift = shifts.filtered(
            lambda shift: shift.employee_id == receiver_employee)
        unrelated_shift = shifts.filtered(lambda shift: shift.employee_id == self.emp_manager)
        exchange = self.env['staff.shift.exchange'].with_user(self.user_employee).create({
            'requester_shift_id': requester_shift.id,
            'target_employee_id': self.env['hr.employee.public'].browse(
                receiver_employee.id).id,
        })

        receiver_lines = self.env['staff.schedule.line'].with_user(receiver_user).search([
            ('id', 'in', shifts.ids),
        ])
        self.assertEqual(set(receiver_lines.ids), {requester_shift.id, target_shift.id})
        self.assertNotIn(unrelated_shift, receiver_lines)

        exchange.with_user(receiver_user).write({'target_shift_id': target_shift.id})
        exchange.with_user(receiver_user).action_accept()
        exchange.with_user(self.user_manager).action_approve()
        requester_shift.invalidate_recordset(['employee_id'])
        target_shift.invalidate_recordset(['employee_id'])
        self.assertEqual(requester_shift.employee_id, receiver_employee)
        self.assertEqual(target_shift.employee_id, self.emp_employee)

    def _create_future_replacement_shift(self, include_candidate_shift=False):
        self.emp_employee.branch_id = self.branch_a
        self.emp_employee.job_id = self.job
        self.emp_manager.branch_id = self.branch_a
        self.emp_manager.job_id = self.job
        week_start = self.env['staff.schedule']._default_week_start() + timedelta(days=7)
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
        })
        shift_specs = [(self.emp_employee, 9, 12)]
        if include_candidate_shift:
            shift_specs.append((self.emp_manager, 9, 12))
        lines = self.env['staff.schedule.line'].create([
            {
                'schedule_id': schedule.id,
                'employee_id': employee.id,
                'job_id': self.job.id,
                'date_start': fields.Datetime.to_string(
                    datetime.combine(week_start, time(start_hour))),
                'date_end': fields.Datetime.to_string(
                    datetime.combine(week_start, time(end_hour))),
            }
            for employee, start_hour, end_hour in shift_specs
        ])
        schedule.action_publish()
        return lines.filtered(lambda line: line.employee_id == self.emp_employee), week_start

    def _create_replacement_request(self, shift):
        return self.env['staff.replacement.request'].with_user(self.user_manager).create({
            'shift_id': shift.id,
        })

    def test_16_emergency_replacement_requires_manager_approval(self):
        shift, _week_start = self._create_future_replacement_shift()
        request = self._create_replacement_request(shift)
        candidate = self.env['hr.employee.public'].browse(self.emp_manager.id)
        self.assertIn(candidate.id, request.recommended_employee_ids.ids)

        request.with_user(self.user_manager).write({
            'replacement_employee_id': candidate.id,
        })
        request.with_user(self.user_manager).action_approve()
        shift.invalidate_recordset(['employee_id'])
        request.invalidate_recordset(['state'])
        self.assertEqual(shift.employee_id, self.emp_manager)
        self.assertEqual(request.state, 'approved')

    def test_17_existing_shift_conflict_excludes_replacement_candidate(self):
        shift, _week_start = self._create_future_replacement_shift(
            include_candidate_shift=True)
        request = self._create_replacement_request(shift)
        self.assertNotIn(self.emp_manager.id, request.recommended_employee_ids.ids)

    def test_18_approved_leave_excludes_replacement_candidate(self):
        shift, _week_start = self._create_future_replacement_shift()
        leave_type = self.env['hr.work.entry.type'].search([
            ('time_off_selectable', '=', True),
            ('requires_allocation', '=', False),
            ('count_as', '=', 'absence'),
            ('leave_validation_type', '!=', 'both'),
        ], limit=1)
        self.assertTrue(leave_type)
        leave = self.env['hr.leave'].create({
            'employee_id': self.emp_manager.id,
            'work_entry_type_id': leave_type.id,
            'request_date_from': shift.date_start.date(),
            'request_date_to': shift.date_start.date(),
        })
        leave.action_approve(check_state=False)
        self.assertEqual(leave.state, 'validate')

        request = self._create_replacement_request(shift)
        self.assertNotIn(self.emp_manager.id, request.recommended_employee_ids.ids)

    def test_19_job_skill_level_is_required_for_replacement(self):
        shift, _week_start = self._create_future_replacement_shift()
        skill_type = self.env['hr.skill.type'].create({
            'name': 'Replacement Test Skill',
            'skill_ids': [(0, 0, {'name': 'Replacement Test Qualification'})],
            'skill_level_ids': [
                (0, 0, {'name': 'Basic', 'level_progress': 25}),
                (0, 0, {'name': 'Qualified', 'level_progress': 75}),
            ],
        })
        skill = skill_type.skill_ids
        qualified_level = skill_type.skill_level_ids.filtered(
            lambda level: level.level_progress == 75)
        self.env['hr.job.skill'].create({
            'job_id': self.job.id,
            'skill_type_id': skill_type.id,
            'skill_id': skill.id,
            'skill_level_id': qualified_level.id,
        })
        qualified_employee = self.env['hr.employee'].create({
            'name': 'Qualified Replacement',
            'branch_id': self.branch_a.id,
            'job_id': self.job.id,
            'work_location_id': self.work_location.id,
            'company_id': self.company.id,
            'employee_skill_ids': [(0, 0, {
                'skill_type_id': skill_type.id,
                'skill_id': skill.id,
                'skill_level_id': qualified_level.id,
            })],
        })
        request = self._create_replacement_request(shift)
        self.assertNotIn(self.emp_manager.id, request.recommended_employee_ids.ids)
        self.assertIn(qualified_employee.id, request.recommended_employee_ids.ids)

    def test_20_fixed_work_calendar_excludes_out_of_hours_replacement(self):
        shift, _week_start = self._create_future_replacement_shift()
        calendar = self.env['resource.calendar'].create({
            'name': 'Afternoon Only',
            'company_id': self.company.id,
            'attendance_ids': [(0, 0, {
                'dayofweek': '0',
                'hour_from': 13,
                'hour_to': 17,
            })],
        })
        self.emp_manager.sudo().current_version_id.resource_calendar_id = calendar
        request = self._create_replacement_request(shift)
        self.assertNotIn(self.emp_manager.id, request.recommended_employee_ids.ids)

    def test_21_cross_branch_replacement_requires_home_branch_surplus(self):
        shift, week_start = self._create_future_replacement_shift()
        self.emp_manager_b.job_id = self.job
        home_schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_b.id,
            'week_start': week_start,
            'line_ids': [
                (0, 0, {
                    'employee_id': employee.id,
                    'job_id': self.job.id,
                    'date_start': fields.Datetime.to_string(
                        datetime.combine(week_start, time(9))),
                    'date_end': fields.Datetime.to_string(
                        datetime.combine(week_start, time(12))),
                })
                for employee in self._create_home_branch_employees()
            ],
        })
        home_schedule.action_publish()
        requirement = self.env['staff.schedule.requirement'].create({
            'schedule_id': home_schedule.id,
            'job_id': self.job.id,
            'date_start': fields.Datetime.to_string(
                datetime.combine(week_start, time(9))),
            'date_end': fields.Datetime.to_string(
                datetime.combine(week_start, time(12))),
            'required_count': 2,
        })
        request = self._create_replacement_request(shift)
        self.assertNotIn(self.emp_manager_b.id, request.recommended_employee_ids.ids)

        requirement.write({'required_count': 1})
        request.invalidate_recordset(['recommended_employee_ids'])
        self.assertIn(self.emp_manager_b.id, request.recommended_employee_ids.ids)

    def _create_home_branch_employees(self):
        return self.env['hr.employee'].create([
            {
                'name': 'Home Branch Employee %s' % index,
                'branch_id': self.branch_b.id,
                'job_id': self.job.id,
                'work_location_id': self.work_location.id,
                'company_id': self.company.id,
            }
            for index in range(1, 3)
        ])

    def _create_deployment_scenario(self, candidate_count=1, home_required_count=None):
        self.emp_employee.branch_id = self.branch_a
        self.emp_employee.job_id = self.job
        self.emp_manager_b.branch_id = self.branch_b
        self.emp_manager_b.job_id = self.job
        week_start = self.env['staff.schedule']._default_week_start() + timedelta(days=7)
        start = fields.Datetime.to_string(
            datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(
            datetime.combine(week_start, time(12)))

        candidates = self.emp_manager_b
        for index in range(2, candidate_count + 1):
            candidates |= self.env['hr.employee'].create({
                'name': 'Deployment Candidate %s' % index,
                'branch_id': self.branch_b.id,
                'job_id': self.job.id,
                'work_location_id': self.work_location.id,
                'company_id': self.company.id,
            })

        destination_schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [(0, 0, {
                'employee_id': self.emp_employee.id,
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
            })],
            'requirement_ids': [(0, 0, {
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
                'required_count': 2,
            })],
        })
        destination_schedule.action_publish()

        home_staff = self.env['hr.employee'].create([
            {
                'name': 'Deployment Home Staff %s' % index,
                'branch_id': self.branch_b.id,
                'job_id': self.job.id,
                'work_location_id': self.work_location.id,
                'company_id': self.company.id,
            }
            for index in range(1, candidate_count + 2)
        ])
        home_schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_b.id,
            'week_start': week_start,
            'line_ids': [(0, 0, {
                'employee_id': employee.id,
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
            }) for employee in home_staff],
            'requirement_ids': [(0, 0, {
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
                'required_count': (
                    home_required_count
                    if home_required_count is not None
                    else len(home_staff) - 1
                ),
            })],
        })
        home_schedule.action_publish()
        return destination_schedule.requirement_ids, candidates, home_schedule.requirement_ids

    def _create_deployment_request(self, requirement):
        return self.env['staff.branch.deployment'].with_user(self.user_manager).create({
            'requirement_id': requirement.id,
        })

    def test_22_deployment_requires_approval_and_records_destination_shift(self):
        requirement, candidates, home_requirement = self._create_deployment_scenario()
        deployment = self._create_deployment_request(requirement)
        candidate = candidates[0]
        self.assertIn(candidate.id, deployment.recommended_employee_ids.ids)
        deployment.with_user(self.user_manager).write({'employee_id': candidate.id})

        with self.assertRaises(AccessError):
            deployment.with_user(self.user_employee).action_approve()
        self.assertFalse(deployment.schedule_line_id)
        self.assertEqual(candidate.branch_id, self.branch_b)

        deployment.with_user(self.user_manager).action_approve()
        deployment.invalidate_recordset(['state', 'schedule_line_id'])
        requirement.invalidate_recordset(['actual_count', 'shortage_count', 'staffing_status'])
        self.assertEqual(deployment.state, 'approved')
        self.assertEqual(deployment.schedule_line_id.employee_id, candidate)
        self.assertEqual(deployment.schedule_line_id.branch_id, self.branch_a)
        self.assertEqual(deployment.schedule_line_id.deployment_request_id, deployment)
        self.assertEqual(candidate.branch_id, self.branch_b)
        self.assertEqual(requirement.actual_count, requirement.required_count)
        self.assertEqual(home_requirement.staffing_status, 'overstaffed')

    def test_23_home_branch_without_surplus_excludes_deployment_candidate(self):
        requirement, candidates, _home_requirement = self._create_deployment_scenario(
            home_required_count=2)
        deployment = self._create_deployment_request(requirement)
        self.assertNotIn(candidates[0].id, deployment.recommended_employee_ids.ids)

        with self.assertRaises(ValidationError):
            deployment.with_user(self.user_manager).write({
                'employee_id': candidates[0].id,
            })

    def test_24_only_destination_branch_manager_can_request_deployment(self):
        requirement, _candidates, _home_requirement = self._create_deployment_scenario()
        with self.assertRaises(AccessError):
            self.env['staff.branch.deployment'].with_user(self.user_manager_b).create({
                'requirement_id': requirement.id,
            })

    def test_25_deployment_cannot_overfill_requirement(self):
        requirement, candidates, _home_requirement = self._create_deployment_scenario(
            candidate_count=2)
        first_request = self._create_deployment_request(requirement)
        second_request = self._create_deployment_request(requirement)
        first_request.with_user(self.user_manager).write({
            'employee_id': candidates[0].id,
        })
        second_request.with_user(self.user_manager).write({
            'employee_id': candidates[1].id,
        })

        first_request.with_user(self.user_manager).action_approve()
        with self.assertRaises(ValidationError):
            second_request.with_user(self.user_manager).action_approve()

        requirement.invalidate_recordset(['actual_count', 'shortage_count'])
        second_request.invalidate_recordset(['state'])
        self.assertEqual(requirement.shortage_count, 0)
        self.assertEqual(second_request.state, 'requested')

    def test_26_workforce_hours_and_cost_summary_respects_wage_access(self):
        self.emp_employee.branch_id = self.branch_a
        self.emp_employee.job_id = self.job
        self.emp_manager.branch_id = self.branch_a
        self.emp_manager.job_id = self.job
        employee_version = self.emp_employee.sudo().current_version_id
        manager_version = self.emp_manager.sudo().current_version_id
        weekly_hours = employee_version.resource_calendar_id.hours_per_week
        self.assertGreater(weekly_hours, 0)

        week_start = self.env['staff.schedule']._default_week_start()
        start = fields.Datetime.to_string(
            datetime.combine(week_start, time(9)))
        end = fields.Datetime.to_string(
            datetime.combine(week_start, time(17)))
        schedule = self.env['staff.schedule'].create({
            'branch_id': self.branch_a.id,
            'week_start': week_start,
            'line_ids': [
                (0, 0, {
                    'employee_id': employee.id,
                    'job_id': self.job.id,
                    'date_start': start,
                    'date_end': end,
                })
                for employee in (self.emp_employee | self.emp_manager)
            ],
            'requirement_ids': [(0, 0, {
                'job_id': self.job.id,
                'date_start': start,
                'date_end': end,
                'required_count': 3,
            })],
        })

        employee_version.wage = 3000
        manager_version.wage = 0
        self.assertEqual(schedule.scheduled_hours, 16)
        self.assertEqual(schedule.required_hours, 24)
        self.assertEqual(schedule.hours_variance, -8)
        with self.assertRaises(AccessError):
            schedule.with_user(self.user_manager).read(['estimated_gross_wage_cost'])

        self.user_manager.write({
            'group_ids': [(4, self.env.ref('hr.group_hr_manager').id)],
        })
        expected_cost = 3000 * 12 / (52 * weekly_hours) * 8
        self.assertAlmostEqual(
            schedule.with_user(self.user_manager).estimated_gross_wage_cost,
            expected_cost,
            places=2,
        )
        self.assertEqual(
            schedule.with_user(self.user_manager).cost_missing_shifts, 1)

