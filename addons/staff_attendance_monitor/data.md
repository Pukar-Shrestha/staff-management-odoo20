# Staff Attendance Monitor

This is an installable Odoo 20 addon. It records one attendance entry per
employee per day, with check-in/check-out actions, breaks, and calculated
working time, lateness, early departure, and overtime.

## Run locally with Docker

Install Docker Desktop, clone the repository, and run these commands from its
root directory:

```sh
git clone https://github.com/Pukar-Shrestha/staff-management-odoo20.git
cd staff-management-odoo20
docker compose -f docker-compose.attendance.yml up -d
docker compose -f docker-compose.attendance.yml logs -f odoo
```

If you already cloned the repository, run `git pull origin main` first.

Open [http://localhost:8069](http://localhost:8069). Create a database named
`attendance_demo`, enter `attendance-dev` as the master password, set an
administrator password, and enable demonstration data.
Then open **Apps**, update the app list if prompted, search for **Staff
Attendance Monitor**, and install it. The account needs the HR Officer or HR
Manager role; grant it under **Settings > Users & Companies > Users** if
needed. Then open **Employees > Attendance Monitor**.

The Compose file uses development-only database credentials and binds Odoo to
the local computer. Do not expose this setup to the public internet.

## Try the sample data

With demonstration data enabled when creating the database, the addon creates
two employees and two completed attendance examples for February 2, 2026:

| Employee | Shift | Check in/out | Break | Expected result |
| --- | --- | --- | --- | --- |
| Maya Chen | 09:00-17:00 | 09:05-17:35 | 12:00-12:30 | Present; 8 hours worked |
| Arun Thapa | 09:00-17:00 | 09:16-18:00 | 12:00-12:30 | Late; 8 hours 14 minutes worked |

These are demo records only; they do not depend on data from another
installation. The times in the table are UTC; Odoo displays them in the
configured user's timezone. If the database was created without demo data,
create an employee and attendance entry manually instead.

## Process a workday

1. In **Employees > Attendance Monitor**, create an entry and select an
   employee and attendance date.
2. Enter the planned shift start and end. The defaults are a 10-minute grace
   period, 8 required working hours, and a 4-hour half-day threshold; adjust
   them if the employee's policy differs.
3. Click **Check In** when the shift begins.
4. Use **Start Break** and **End Break** for each break. A break must be ended
   before checking out.
5. Click **Check Out** at the end of the shift. The record calculates working
   time after breaks, late minutes after the grace period, early departure,
   overtime, and the final attendance status.

The module records a single shift per employee per date. It does not yet
automatically create absences, sync biometric devices, approve leave, or
calculate payroll deductions.

## Stop the local services

```sh
docker compose -f docker-compose.attendance.yml down
```

This stops the containers and keeps the local database volume. To remove the
attendance demo database data as well, use
`docker compose -f docker-compose.attendance.yml down -v`.
