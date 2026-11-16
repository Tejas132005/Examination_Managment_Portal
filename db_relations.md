| Relationship | Type | Description |
| --- | --- | --- |
| `users` → `examiner_profiles` | 1:1 | Each examiner user has one profile |
| `users` → `student_profiles` | 1:1 | Each student user has one profile |
| `courses` → `exams` | 1:N | A course has many exams |
| `exams` ↔ `examiner_profiles` | M:N | Via `exam_examiners` junction table |
| `exams` → `rubrics` | 1:N | Each exam has multiple rubric criteria |
| `exams` → `exam_slots` | 1:N | Each exam has multiple time slots |
| `examiner_profiles` → `exam_slots` | 1:N | Each examiner creates slots |
| `exam_slots` → `bookings` | 1:N | Students book into slots |
| `student_profiles` → `bookings` | 1:N | A student has many bookings |
| `bookings` → `evaluations` | 1:1 | One evaluation per booking |
| `bookings` → `booking_logs` | 1:N | Audit trail of booking actions |
| `evaluations` → `evaluation_scores` | 1:N | Per-rubric scores for each evaluation |