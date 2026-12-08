# -*- coding: utf-8 -*-
{
    'name': 'Staff Management',
    'version': '20.0.1.0.0',
    'category': 'Human Resources/Staff Management',
    'sequence': 70,
    'summary': 'Multi-branch employee scheduling, manpower management, and shift allocation',
    'description': """
Staff Management
================
Simplifies employee scheduling, workforce allocation, and manpower management
across multiple business branches while reusing standard Odoo 20 HR features.
    """,
    'author': 'Staff Management',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'mail',
        'hr',
        'hr_holidays',
        'hr_skills',
        'resource',
    ],
    'data': [
        'security/staff_management_security.xml',
        'security/ir.access.csv',
        'views/staff_branch_views.xml',
        'views/staff_schedule_views.xml',
        'views/staff_manpower_views.xml',
        'views/staff_shift_exchange_views.xml',
        'views/staff_replacement_views.xml',
        'views/staff_branch_deployment_views.xml',
        'views/staff_schedule_report_views.xml',
        'views/hr_employee_views.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/staff.branch.csv',
        'demo/hr.job.csv',
        'demo/hr.employee.csv',
        'demo/staff_schedule.xml',
        'demo/staff_manpower_requirement.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

