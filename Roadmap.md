# Roadmap — Academic Integrity System School Model

## Sprint 1: Backend Auth & Roles

1. `backend/app/models.py`
   - Add approval status to user.
   - Student: approved.
   - Teacher: pending.

2. `backend/app/api/auth.py`
   - Register Student/Teacher only.
   - Teacher account pending after register.
   - Login blocked for pending teacher.
   - Remove Swagger login route.
   - Admin approve/reject teacher.

3. `backend/app/core/deps.py`
   - Swagger Authorize: one token field.
   - Pending user blocked from protected routes.

4. `backend/app/main.py`
   - First admin created from `.env`.
   - Remove seed data.
   - Remove `v1` from all routes.

5. `.env.example`
   - Add `ADMIN_EMAIL`.
   - Add `ADMIN_PASSWORD`.

6. Test
   - Student register and login.
   - Teacher register, login blocked.
   - Admin approve teacher.
   - Teacher login.
   - Fresh database: zero data.

## Sprint 2: Backend Student Submit & AI

1. `backend/app/api/ai.py`
   - Submit text.
   - Upload document.
   - Empty corpus handling.
   - Assessment optional.
   - Check similarity against all other students.

2. `backend/app/services/ai_similarity.py`
   - Dynamic similarity checking.
   - No static dataset.

3. Dashboard route file
   - Student: own numbers.
   - Teacher/Admin: full numbers.

4. Test
   - Student 1 upload: original.
   - Student 2 upload copy: 100%, case created.
   - Student 3 upload different: original.

## Sprint 3: Backend Teacher Decision & Appeal

1. Cases/decisions route files
   - Teacher gives judgement.
   - Student sees own judgement on dashboard.

2. Appeals route file
   - Student appeal after decision.
   - Teacher resolve: UPHELD / OVERTURNED / MODIFIED.
   - Student sees final outcome on dashboard.

3. Test
   - Judgement reflects on student dashboard.
   - Appeal outcome reflects on student dashboard.
   - Other student blocked.

## Sprint 4: Frontend Simple School UI

1. `frontend/src/pages/Auth.jsx`
   - Register Student/Teacher.
   - Teacher pending message.
   - Remove demo buttons.

2. Submit and result pages
   - Remove technical data.
   - Show similarity %, Original/Copied, matched student.

3. Dashboard, Cases, Appeals pages
   - Simple school language.
   - Judgement and appeal outcome.

4. Admin page
   - Pending teacher approve/reject.
   - User management.

5. Frontend API calls
   - Remove `v1` from all route URLs.

6. Test
   - Full school flow in browser.

## Sprint 5: Final Verification

1. Fresh user end-to-end test.
2. Student, Teacher, Admin role test.
3. PDF upload test.
4. UI visual check.
5. README and review guide update.
