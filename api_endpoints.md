# Examination Management Portal — All API / Route Endpoints

> [!NOTE]
> This project is a server-rendered Flask application (Jinja2 templates). There is also an empty `api` blueprint (`/api`) that is **commented out** in `__init__.py` and has no routes defined yet. All endpoints below serve HTML or perform form-based redirects.

---

## 1. Auth Blueprint — prefix: `/`

| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 1 | GET | `/` | `index` | Root redirect — authenticated users go to their dashboard, others to login |
| 2 | GET, POST | `/login` | `login` | Login page & form handler |
| 3 | GET, POST | `/register/student` | `register_student` | Student self-registration |
| 4 | GET, POST | `/register/examiner` | `register_examiner` | Examiner self-registration (status = Pending) |
| 5 | GET | `/pending` | `pending` | Shows "awaiting admin approval" page for unapproved examiners |
| 6 | POST | `/logout` | `logout` | Logs out the current user |

---

## 2. Admin Blueprint — prefix: `/admin`

### Dashboard & Search
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 7 | GET | `/admin/dashboard` | `dashboard` | Admin dashboard with stats, pending examiners, recent bookings |
| 8 | GET | `/admin/search` | `search` | Global search across students, examiners, exams, courses, bookings |

### Courses
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 9 | GET | `/admin/courses` | `courses` | List/filter/search courses (paginated) |
| 10 | GET, POST | `/admin/courses/new` | `course_new` | Create a new course |
| 11 | GET, POST | `/admin/courses/<course_id>/edit` | `course_edit` | Edit an existing course |
| 12 | POST | `/admin/courses/<course_id>/toggle` | `course_toggle` | Toggle course Active/Inactive status |
| 13 | POST | `/admin/courses/<course_id>/delete` | `course_delete` | Delete course (or mark Inactive if it has exams) |

### Examiners
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 14 | GET | `/admin/examiners` | `examiners` | List/filter/search examiners (paginated) |
| 15 | GET, POST | `/admin/examiners/new` | `examiner_new` | Admin creates a pre-approved examiner |
| 16 | POST | `/admin/examiners/<pid>/approve` | `examiner_approve` | Approve a pending examiner |
| 17 | POST | `/admin/examiners/<pid>/deactivate` | `examiner_deactivate` | Deactivate an examiner (blocks login) |
| 18 | POST | `/admin/examiners/<pid>/reactivate` | `examiner_reactivate` | Reactivate a deactivated examiner |

### Students
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 19 | GET | `/admin/students` | `students` | List/search students (paginated) |

### Exams
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 20 | GET | `/admin/exams` | `exams` | List/filter/search exams (paginated, with soft-delete toggle) |
| 21 | GET, POST | `/admin/exams/new` | `exam_new` | Create a new exam (Draft status) |
| 22 | GET | `/admin/exams/<exam_id>` | `exam_detail` | Exam detail view with status actions & rubrics |
| 23 | GET, POST | `/admin/exams/<exam_id>/edit` | `exam_edit` | Edit exam details & assigned examiners |
| 24 | POST | `/admin/exams/<exam_id>/delete` | `exam_delete` | Delete exam (soft-delete if bookings exist) |
| 25 | POST | `/admin/exams/<exam_id>/restore` | `exam_restore` | Restore a soft-deleted exam |
| 26 | POST | `/admin/exams/<exam_id>/status/<action>` | `exam_status` | Status transitions: `open_slots`, `close_slots`, `open_booking`, `close_booking`, `complete` |
| 27 | POST | `/admin/exams/<exam_id>/results` | `exam_toggle_results` | Publish / unpublish exam results |

### Rubrics
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 28 | GET, POST | `/admin/exams/<exam_id>/rubrics/new` | `rubric_new` | Add a rubric criterion to an exam |
| 29 | GET, POST | `/admin/rubrics/<rubric_id>/edit` | `rubric_edit` | Edit a rubric criterion |
| 30 | POST | `/admin/rubrics/<rubric_id>/delete` | `rubric_delete` | Delete a rubric criterion |

### Slots
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 31 | GET | `/admin/slots` | `slots` | List/filter all exam slots (by exam, examiner, status, time) |
| 32 | GET | `/admin/slots/<slot_id>` | `slot_detail` | Slot detail with booked students |
| 33 | GET, POST | `/admin/slots/<slot_id>/change-examiner` | `slot_change_examiner` | Reassign a slot to a different examiner |

### Bookings
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 34 | GET | `/admin/bookings` | `bookings` | List/filter/search all bookings (paginated) |
| 35 | GET | `/admin/bookings/<booking_id>` | `booking_detail` | Booking detail with audit log |
| 36 | GET, POST | `/admin/bookings/<booking_id>/reschedule` | `booking_reschedule` | Move a booking to a different slot |

---

## 3. Examiner Blueprint — prefix: `/examiner`

### Dashboard & Exams
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 37 | GET | `/examiner/dashboard` | `dashboard` | Examiner dashboard: stats, upcoming slots, open exams |
| 38 | GET | `/examiner/exams` | `exams` | List assigned exams with slot/booking counts |

### Slots
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 39 | GET | `/examiner/slots` | `slots` | List own slots (filterable by exam, upcoming/past) |
| 40 | GET, POST | `/examiner/slots/new` | `slot_new` | Create a new exam slot |
| 41 | GET, POST | `/examiner/slots/<slot_id>/edit` | `slot_edit` | Edit an own slot (only if no bookings) |
| 42 | POST | `/examiner/slots/<slot_id>/delete` | `slot_delete` | Delete/cancel an own slot |
| 43 | GET | `/examiner/slots/<slot_id>/students` | `slot_students` | View students booked into a specific slot |

### Booked Students
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 44 | GET | `/examiner/students` | `booked_students` | All students booked across own slots (filterable) |

### Evaluations
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 45 | GET | `/examiner/evaluations` | `evaluations` | Evaluation hub: pending / done / upcoming tabs |
| 46 | GET, POST | `/examiner/bookings/<booking_id>/evaluate` | `evaluate` | Evaluate a student (rubric-based scoring) or view existing evaluation |

---

## 4. Student Blueprint — prefix: `/student`

### Dashboard
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 47 | GET | `/student/dashboard` | `dashboard` | Student dashboard: available exams, upcoming bookings, recent results |

### Exams
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 48 | GET | `/student/exams` | `exams` | Browse/search visible exams (filterable by type, course, availability) |
| 49 | GET | `/student/exams/<exam_id>` | `exam_detail` | Exam detail with bookable slots |

### Bookings
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 50 | POST | `/student/slots/<slot_id>/book` | `book_slot` | Book a slot for an exam (atomic seat reservation) |
| 51 | POST | `/student/bookings/<booking_id>/cancel` | `cancel_booking` | Cancel an active booking |
| 52 | GET | `/student/bookings` | `bookings` | View current active bookings (schedule) |
| 53 | GET | `/student/history` | `history` | Full booking history (filterable by status) |

### Results
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 54 | GET | `/student/results` | `results` | View published exam results |
| 55 | GET | `/student/results/<booking_id>` | `scorecard` | Detailed scorecard for a single evaluation |

### Profile
| # | Method | URL | Function | Description |
|---|--------|-----|----------|-------------|
| 56 | GET, POST | `/student/profile` | `profile` | Edit profile (name, phone) & change password |

---

## 5. Error Handlers (App-level)

| Method | URL Pattern | Description |
|--------|-------------|-------------|
| ANY | — (403) | Returns `errors/403.html` |
| ANY | — (404) | Returns `errors/404.html` |

---

## Summary

| Blueprint | Prefix | # of Endpoints | Auth Required |
|-----------|--------|:-:|---|
| **Auth** | `/` | 6 | Login/register are public; logout needs login |
| **Admin** | `/admin` | 30 | `role_required("admin")` |
| **Examiner** | `/examiner` | 10 | `approved_examiner_required` |
| **Student** | `/student` | 10 | `role_required("student")` |
| **Total** | — | **56** | — |
