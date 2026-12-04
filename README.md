# SmartAttend

A runnable starter implementation of a classroom attendance platform.

## Included
- FastAPI backend, JWT login, role checks
- PostgreSQL via Docker Compose (SQLite fallback for local Python runs)
- Class and student management
- Session lifecycle (start, pause, resume, end)
- Face enrollment and recognition using InsightFace when installed
- Database-enforced duplicate attendance prevention
- Automatic absentee calculation at session close
- React/Vite frontend with login, overview, class/student/session controls and webcam capture
- CSV attendance export
- API docs at `/docs`

## Important scope and safety
This is a functional foundation, not a certified commercial biometric system. Before real institutional use:
1. Obtain informed consent and provide a non-biometric/manual attendance alternative.
2. Complete a privacy and security assessment under applicable Indian data-protection requirements.
3. Validate recognition thresholds on representative consenting participants and camera conditions.
4. Add a validated presentation-attack-detection (PAD) model. Blink/head-turn prompts alone are not reliable anti-spoofing.
5. Use HTTPS, managed secrets, backups, monitoring, retention/deletion workflows and institutional access controls.
6. Do not use this system as the sole basis for disciplinary or high-impact decisions.

InsightFace's code is MIT-licensed, but pretrained model weights have separate licensing terms. Review the model/license terms before institutional or commercial deployment. The default `buffalo_l` model is downloaded by InsightFace on first use.

## Quick start (Docker)
1. Install Docker Desktop.
2. Copy `.env.example` to `.env` and change `SECRET_KEY`.
3. From this directory run:
   ```bash
   docker compose up --build
   ```
4. Open `http://localhost:5173`.
5. Sign in with the bootstrap admin credentials from `.env` (defaults: `admin@smartattend.local` / `ChangeMe123!`).
6. Open API docs at `http://localhost:8000/docs`.

The first face-engine initialization may download model files and can take time. For the webcam, allow browser camera permission. Localhost is treated as a secure context by modern browsers.

## Local development without Docker
Backend:
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy ..\.env.example ..\.env   # Windows; use cp on macOS/Linux
uvicorn app.main:app --reload
```
Frontend:
```bash
cd frontend
npm install
npm run dev
```
Set `VITE_API_URL=http://localhost:8000` in `frontend/.env` if needed.

## First-time setup
The backend creates tables on startup for easy local setup and creates the bootstrap administrator. For production, use Alembic migrations rather than relying on `create_all`; migration scaffolding is included in `backend/alembic.ini` and `backend/alembic/`.

Create a class using the API (`POST /api/classes`) while logged in as admin, then create students and enroll faces. A teacher account can be created by an administrator using `POST /api/users` (admin only). The initial UI focuses on the end-to-end teacher/admin workflow; student self-service pages and advanced analytics are extension points.

## Face enrollment and attendance
- Enrollment accepts one image per request and rejects zero/multiple faces.
- Recognition only compares against students enrolled in the active session's class and section.
- Attendance uniqueness is enforced by a database unique constraint on `(session_id, student_id)`.
- Repeated recognition returns the original attendance timestamp; it does not overwrite it.
- The recognition endpoint expects a JPEG/PNG image upload.
- The default engine uses InsightFace `FaceAnalysis`. If model setup fails, the API returns a clear error rather than silently using fake recognition.

## Deployment
For a small pilot, deploy the Docker Compose stack on a Linux VM with a persistent PostgreSQL volume and a reverse proxy (Caddy/Nginx) providing HTTPS. Set a strong `SECRET_KEY`, restrict CORS, use a managed database where possible, and never expose PostgreSQL publicly. The included Compose file is for development/small controlled pilots, not high-availability production. Browser webcam access on a remote deployment requires HTTPS.


## Updated focused navigation
The UI now contains only five pages: Dashboard, Enroll Student, Today's Attendance, Attendance Session, and Monthly Excel Report. Student face enrollment captures a webcam frame directly using browser camera permission and sends it to the existing face-enrollment endpoint; there is no file picker in the workflow.

### Update an existing installation
Copy these updated project files over the existing project, preserving your existing `.env`. Then run from the project root:
```powershell
docker compose up -d --build backend frontend
```
The backend installs `openpyxl` for monthly Excel exports. Do not run `docker compose down -v`; that would delete your PostgreSQL data volume. Camera access on a remote deployment requires HTTPS; localhost is supported for development.
