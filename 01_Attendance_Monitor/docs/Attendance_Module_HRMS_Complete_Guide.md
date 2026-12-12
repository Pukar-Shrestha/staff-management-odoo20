# Attendance Module (HRMS) -- Complete Cases & Business Logic

## Overview

An attendance module records an employee's working time, applies company
policies, and integrates with leave, payroll, shifts, and appraisal.

Typical flow:

1.  Shift starts.
2.  Employee checks in.
3.  System validates grace period.
4.  Working hours are calculated.
5.  Breaks are deducted.
6.  Early out or overtime rules are applied.
7.  Final attendance status is determined.

------------------------------------------------------------------------

## 1. Presence Statuses

  -----------------------------------------------------------------------
  Status                            Meaning
  --------------------------------- -------------------------------------
  Present                           Employee worked normally.

  Absent                            Employee did not work without
                                    approved leave.

  Half Day                          Employee worked less than required
                                    hours but meets half-day policy.

  Work From Home (WFH)              Employee worked remotely.

  On Duty (OD)                      Employee worked outside the office.

  Holiday                           Company holiday.

  Weekly Off                        Scheduled day off.

  Comp Off                          Leave taken using earned compensatory
                                    leave.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 2. Leave Types

### Paid Leave

-   Casual Leave (CL)
-   Sick Leave (SL)
-   Earned Leave (EL)
-   Annual Leave
-   Maternity Leave
-   Paternity Leave
-   Marriage Leave
-   Bereavement Leave
-   Compensatory Off

### Unpaid Leave

-   Leave Without Pay (LWP)
-   Unauthorized Leave
-   Absconding

### Special Leave

-   Emergency Leave
-   Optional/Festival Leave
-   Study Leave
-   Jury/Court Leave
-   Military Leave

------------------------------------------------------------------------

## 3. Time-Based Attendance Cases

### Late Arrival

Example:

-   Shift starts: 9:00 AM
-   Check-in: 9:12 AM

Result: Late.

### Early Departure

Example:

-   Shift ends: 6:00 PM
-   Check-out: 5:35 PM

Result: Early Out.

### Other Punch Cases

-   Missing Check-in
-   Missing Check-out
-   Double Punch
-   Invalid Punch

------------------------------------------------------------------------

## 4. Break Cases

  Case                   Meaning
  ---------------------- --------------------------------
  Lunch Break            Scheduled meal break
  Tea Break              Short break
  Personal Break         Optional break
  Extended Break         Exceeded allowed duration
  Missing Break Return   Employee never punched back in

Example:

-   Allowed lunch: 1 hour
-   Actual: 1 hour 35 minutes
-   Extra 35 minutes may be deducted.

------------------------------------------------------------------------

# Business Logic

## Grace Period

A grace period allows minor delays without marking late.

Example:

-   Shift: 9:00 AM
-   Grace: 10 minutes

  Check-in   Result
  ---------- ---------
  9:05       Present
  9:10       Present
  9:11       Late

### Monthly Grace Usage

Some companies allow a limited number of grace uses.

Example:

-   3 grace uses per month.
-   The fourth occurrence becomes a Late mark.

------------------------------------------------------------------------

## Late Mark Logic

Example policy:

-   Every 3 late arrivals = Half-day leave.

  Late Count   Result
  ------------ ----------------------
  1            Warning
  2            Warning
  3            Half Day
  6            Full Leave Deduction

------------------------------------------------------------------------

## Early Out Logic

Leaving before shift end beyond an allowed threshold marks Early Out.

Repeated early departures may convert into a Half Day.

------------------------------------------------------------------------

## Working Hours Logic

Formula:

Working Hours = Check-out − Check-in − Break Duration

Example:

Required hours: 8

  Worked Hours      Status
  ----------------- ------------------
  8h                Present
  7h                Policy dependent
  4h                Half Day
  Below threshold   Absent

------------------------------------------------------------------------

## Break Logic

Example:

-   Shift: 9:00--6:00
-   Break: 1:05--2:20

Allowed: 1 hour

Actual: 1 hour 15 minutes

Extra: 15 minutes

Possible actions:

-   Deduct time
-   Mark Extended Break
-   Warning

------------------------------------------------------------------------

# Leave Approval Logic

## Casual Leave

-   Personal work
-   Usually requires prior approval
-   Limited yearly balance

## Sick Leave

-   Same-day request often allowed
-   Medical certificate may be required for extended leave

## Earned Leave

-   Accumulates monthly
-   Can often be carried forward based on policy

------------------------------------------------------------------------

# Emergency Leave Logic

Used for unexpected situations.

Examples:

-   Family emergency
-   Accident
-   Hospitalization
-   Urgent travel

Typical rules:

-   Immediate request allowed
-   Manager informed
-   Documentation later if needed

------------------------------------------------------------------------

# Urgent Leave Logic

Examples:

-   Child becomes sick
-   Home emergency
-   Immediate travel

Rules:

-   Can be requested after shift starts
-   Requires manager approval

------------------------------------------------------------------------

# Occasional Leave Logic

Short personal leave.

Example rules:

-   Limited yearly quota
-   Often cannot be combined with annual leave
-   Prior approval preferred

------------------------------------------------------------------------

# Half-Day Logic

Example:

-   Shift: 9:00--6:00
-   Employee works until 1:00 PM

Result: Half Day.

------------------------------------------------------------------------

# Overtime Logic

Example:

-   Shift ends: 6:00 PM
-   Employee leaves: 8:00 PM

Overtime: 2 hours.

Typical rules:

-   Manager approval
-   Minimum overtime threshold
-   Payment or Comp Off

------------------------------------------------------------------------

# Compensatory Off Logic

Employee works on a holiday or weekend and earns a future leave credit.

Example:

-   Worked Sunday
-   Earned 1 Comp Off

------------------------------------------------------------------------

# Holiday Logic

If an employee does not punch on a public holiday, attendance is
automatically marked as Holiday.

Working on a holiday may generate:

-   Overtime
-   Comp Off

------------------------------------------------------------------------

# Weekly Off Logic

Scheduled rest day.

If an employee works:

-   Overtime or Comp Off may apply.

------------------------------------------------------------------------

# Missing Punch Logic

Example:

Employee forgets checkout.

Workflow:

1.  Employee submits correction.
2.  Manager reviews.
3.  Attendance is recalculated.

------------------------------------------------------------------------

# Attendance Regularization

Used for correcting attendance mistakes.

Examples:

-   Forgot punch
-   Device failure
-   Wrong location

Workflow:

1.  Submit request.
2.  Provide reason.
3.  Manager approval.
4.  Attendance updated.

------------------------------------------------------------------------

# Shift-Based Logic

Supported shift types:

-   Morning
-   Evening
-   Night
-   Rotational

Night shift example:

-   Check-in: 10 PM
-   Check-out: 6 AM next day

System must calculate across dates.

------------------------------------------------------------------------

# Flexible Shift Logic

Instead of a fixed start time:

Example:

-   Allowed check-in: 8--10 AM
-   Employee checks in: 9:45 AM

Required checkout:

-   5:45 PM after completing required hours.

------------------------------------------------------------------------

# Penalty Logic

  Event                Action
  -------------------- -----------------
  First Late           Warning
  Third Late           Half Day
  Fifth Late           Leave Deduction
  Extended Break       Time Deduction
  Missing Punch        Regularization
  Unauthorized Leave   LWP
  Repeated Early Out   Warning

------------------------------------------------------------------------

# Complete Attendance Decision Flow

1.  Shift starts.
2.  Check whether attendance or approved leave exists.
3.  If leave exists, mark Leave/Holiday/Weekly Off.
4.  If employee checks in:
    -   Validate grace period.
    -   Mark Present or Late.
5.  Calculate working hours.
6.  Deduct break duration.
7.  Apply Early Out and Overtime rules.
8.  Final status becomes one of:
    -   Present
    -   Late
    -   Half Day
    -   Absent
    -   Overtime
    -   Holiday
    -   Weekly Off
    -   Leave
