# -*- coding: utf-8 -*-
from psycopg2 import IntegrityError
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAttendanceMonitor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Attendance Test Employee',
            'company_id': cls.env.company.id,
        })

    def test_check_in_break_and_check_out(self):
        attendance = self.env['attendance.monitor'].create({
            'employee_id': self.employee.id,
            'attendance_date': '2026-03-10',
        })

        attendance.action_check_in()
        self.assertEqual(attendance.state, 'in_progress')
        self.assertTrue(attendance.check_in)

        attendance.action_start_break()
        self.assertEqual(attendance.state, 'on_break')
        with self.assertRaises(UserError):
            attendance.action_check_out()

        attendance.action_end_break()
        self.assertEqual(attendance.state, 'in_progress')
        self.assertTrue(attendance.break_ids.end_datetime)

        attendance.action_check_out()
        self.assertEqual(attendance.state, 'done')
        self.assertTrue(attendance.check_out)

    def test_time_metrics_and_one_record_per_day(self):
        attendance = self.env['attendance.monitor'].create({
            'employee_id': self.employee.id,
            'attendance_date': '2026-03-11',
            'shift_start': '2026-03-11 09:00:00',
            'shift_end': '2026-03-11 17:00:00',
            'check_in': '2026-03-11 09:16:00',
            'check_out': '2026-03-11 18:00:00',
            'state': 'done',
        })
        self.env['attendance.monitor.break'].create({
            'attendance_id': attendance.id,
            'start_datetime': '2026-03-11 12:00:00',
            'end_datetime': '2026-03-11 12:30:00',
        })

        self.assertEqual(attendance.late_minutes, 6)
        self.assertEqual(attendance.early_departure_minutes, 0)
        self.assertEqual(attendance.overtime_hours, 0.23)
        self.assertEqual(attendance.attendance_status, 'late')

        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['attendance.monitor'].create({
                'employee_id': self.employee.id,
                'attendance_date': '2026-03-11',
            })
