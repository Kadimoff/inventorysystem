# Student Startup Community - LinkedIn-like Desktop Community (MVP)

This MVP focuses on a green-themed, clean UI using PySide6, with local SQLite storage. The app features a three-panel dashboard (Left: connections, Center: feed, Right: profile) and a basic login flow.

New: API backend (Flask) with simple endpoints for users and posts. Run the API separately and connect the UI to it once ready.

How to run:
- Install: pip install -r requirements.txt
- Run UI: python main.py
- Run API: python api_backend/app.py
- Run web frontend: python3 -m http.server 5174 -d frontend

Web app:
- Frontend: http://127.0.0.1:5174
- API: http://127.0.0.1:3443

Persistence:
- SQLite data is stored in `student_startup_community_app.db`.
- Uploaded files are stored in `uploads/`.
- Runtime backups are stored in `backups/`; uploaded files are mirrored there and restored automatically if a live upload file is missing.
- Admin users can create/list backups from `/admin/backups`.

This project is designed to be extended iteratively. The next steps include connecting real API endpoints, adding profile editing, and richer feed interactions.
