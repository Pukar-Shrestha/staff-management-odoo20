# Staff Management — System Overview

- **Prepared:** 2026-12-08
- **Target:** Odoo 20
- **Module:** `staff_management`

## 1. Purpose and status

Staff Management supports weekly employee scheduling and workforce allocation across multiple branches. It reuses Odoo employee, skills, working-calendar, and Time Off records instead of replacing those standard HR features.

Phases 1–6 are implemented. Phase 7, hours and cost monitoring, is implemented, tested, and deployed to the demo database, and is awaiting user review and acceptance. No later phase is planned.

## 2. Architecture

The module manifest and dependencies are in [`addons/staff_management/__manifest__.py`](addons/staff_management/__manifest__.py). It depends on Odoo `base`, `mail`, `hr`, `hr_holidays`, `hr_skills`, and `resource`.

Core records:

| Model | Responsibility |
|---|---|
| `staff.branch` | Branch configuration and employee assignment |
| `staff.schedule` | Weekly branch schedule and publication state |
| `staff.schedule.line` | Employee, position, and time range for a shift |
| `staff.schedule.requirement` | Required headcount for a position and time range |
| `staff.shift.exchange` | Employee exchange request and approval workflow |
| `staff.replacement.request` | Emergency replacement recommendation and approval |
| `staff.branch.deployment` | Temporary inter-branch deployment request and history |

Employees remain standard Odoo employee records, extended with branch assignment. The module uses separate schedule, requirement, exchange, replacement, and deployment records.

## 3. Main workflows

- **Branch configuration:** Set up branches and associate employees and managers.
- **Weekly scheduling:** Managers create schedules in draft, add shifts, review them, and publish. The module rejects overlapping shifts and shifts during approved leave. Published schedules are locked against direct editing.
- **Manpower requirements:** Managers define headcount by job and time window. Coverage is counted only when a scheduled shift fully covers the requirement window; status is understaffed, adequately staffed, or overstaffed.
- **Shift exchanges:** An employee requests an exchange, the receiving employee responds, and the branch manager approves. Exchanges must be between employees in the same branch and job position; conflicts and approved leave are rechecked before the schedule changes.
- **Emergency replacements:** A manager requests coverage for a future shift on a published schedule. Recommendations consider job skills, approved leave, schedule conflicts, working-calendar limits, weekly hours, and home-branch surplus. Approval reassigns the shift.
- **Inter-branch deployments:** A destination manager requests an employee for one future understaffed requirement on a published schedule. Recommendations check the employee’s home-branch surplus. Approval creates a linked destination shift but does not change the employee’s permanent branch.

Availability and recommendation logic is shared in [`addons/staff_management/models/staff_eligibility.py`](addons/staff_management/models/staff_eligibility.py).

## 4. Roles and access

The module defines **Employee**, **Branch Manager**, and **Administrator** groups.

- Employees can view their personal schedule and submit shift-exchange requests.
- Branch managers manage their branch schedules and requirements and handle branch-level approvals.
- Administrators have broad configuration and record access.

Access rules are scoped by employee, branch manager, and company. Security configuration is in [`addons/staff_management/security/staff_management_security.xml`](addons/staff_management/security/staff_management_security.xml) and [`addons/staff_management/security/ir.access.csv`](addons/staff_management/security/ir.access.csv).

Hours summaries are available to staff managers. Wage-cost fields are restricted to Odoo's `hr.group_hr_manager`; branch managers need that HR group to see costs.

## 5. Hours and cost reporting

The **Hours and Cost** report provides list, pivot, and graph views. Schedule summaries include:

- Scheduled hours: sum of shift durations.
- Required hours: requirement duration multiplied by required headcount.
- Hours variance: scheduled hours minus required hours; negative means a shortfall.
- Estimated gross wage cost and shifts without usable wage data.

The wage estimate is:

`monthly gross wage × 12 ÷ (52 × calendar hours per week) × shift duration`

Missing or zero wage data, or missing weekly calendar hours, is counted as a shift without wage data. Estimates use the schedule's company currency and exclude benefits and overtime; they are not payroll or actual attendance costs. Calculation fields are implemented in [`addons/staff_management/models/staff_schedule.py`](addons/staff_management/models/staff_schedule.py), and report views are in [`addons/staff_management/views/staff_schedule_report_views.xml`](addons/staff_management/views/staff_schedule_report_views.xml).

## 6. Demo environment

The demo database is `staff_management_demo`. It contains the branches **Thamel**, **Patan**, and **Jhamsikhel**, and nine manpower requirements.

At the last report check, the database showed three schedules, each with 72 scheduled hours and 72 required hours. Estimated costs were $0, with nine shifts without wage data per schedule, because the demo employees did not have usable wage data.

The report is available at [Odoo Hours and Cost](http://localhost:8000/odoo/action-275).

## 7. Validation and boundaries

The latest isolated module test run reported 28 tests with no failures or errors. Tests cover role access, scheduling conflicts, leave, manpower coverage, shift exchanges, replacement eligibility, deployments, and cost-field access. See [`addons/staff_management/tests/test_staff_branch.py`](addons/staff_management/tests/test_staff_branch.py).

Key boundaries:

- Deployments are request-based and cover one destination requirement; they are not multi-week transfers.
- Employee recommendations are suggestions. Managers review and approve before schedule changes.
- Cost values are estimates, not actual payroll or attendance calculations.
- Only approved features should be retained; Phase 7 is awaiting user acceptance.
