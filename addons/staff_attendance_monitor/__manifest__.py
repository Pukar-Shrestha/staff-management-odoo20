# -*- coding: utf-8 -*-
{
    'name': 'Staff Attendance Monitor',
    'version': '20.0.1.0.0',
    'category': 'Human Resources/Attendances',
    'summary': 'Track employee attendance, breaks, lateness, and working hours',
    'description': """
Staff Attendance Monitor
========================
Record daily employee check-ins and check-outs, track breaks, and review
working time, lateness, early departures, and overtime.
    """,
    'author': 'Staff Management',
    'license': 'LGPL-3',
    'depends': ['hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/attendance_monitor_views.xml',
    ],
    'demo': [
        'demo/attendance_monitor_demo.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
