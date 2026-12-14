# Findora — Campus Lost & Found

A Flask + SQLite project for reporting lost/found items, suggesting possible text-based matches, and verifying item hand-overs through the Security Desk.

## Features

- Student registration and login with password hashing.
- Public lost/found report board with search and type filters.
- Optional photo upload (JPG, JPEG, PNG, WEBP; max 5 MB).
- Text-based possible-match suggestions using item name, category, location and description. These are suggestions, not AI image recognition.
- Personal report list and status.
- One-time six-digit hand-over codes for Found reports. Codes expire after 30 minutes, are stored as SHA-256 hashes, and are never returned by the public reports API.
- Security Desk login and code verification. Five incorrect attempts lock the current code; the report owner must issue a new one.
- SQLite database with automatic schema upgrades for earlier Findora databases.

## Requirements

- Python 3.10 or newer
- Flask 3.x

## Run on Windows

1. Extract this ZIP into a folder, for example `Desktop\Findora`.
2. Open that folder in VS Code.
3. Open **Terminal → New Terminal**.
4. Create and activate a virtual environment:

   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use Command Prompt terminal and run:

   ```bat
   venv\Scripts\activate.bat
   ```

5. Install packages:

   ```powershell
   pip install -r requirements.txt
   ```

6. Set a Security Desk password in the same terminal. Replace the example with your own password:

   ```powershell
   $env:ADMIN_PASSWORD = "Choose-A-Strong-Local-Password"
   $env:SECRET_KEY = "replace-this-with-a-long-random-secret"
   ```

   These are terminal environment variables for this running session. Set them again whenever you open a new terminal. Do not publish your real passwords.

7. Start the app:

   ```powershell
   python app.py
   ```

8. Open `http://127.0.0.1:5000` in your browser.

## Demo flow

1. Open **Student login** and register two test accounts (one can be used as the finder/report owner).
2. Sign in as the finder and submit a **Found** report. Add an optional photo.
3. On the public board, the owner of that Found report sees **Create hand-over code** on their report.
4. Click it. The six-digit code is shown once to the signed-in report owner. Share it only with the intended claimant for your demonstration.
5. Open **Security Desk** in another tab and sign in using the `ADMIN_PASSWORD` set in the terminal.
6. Enter the report ID and six-digit code. A successful verification changes the report status to **Returned**.
7. The owner can open **View my reports** to see the status.

## Important notes

- This is a college project/demo implementation, not a production identity-verification service. Staff should independently check the claimant's identity and ownership evidence before accepting a code.
- The code is a second check for a supervised hand-over; it does not itself prove ownership.
- The matching feature is heuristic text comparison. It does not use AI or compare photos.
- The generated fallback `SECRET_KEY` changes on each process restart. Set `SECRET_KEY` before any deployment. Use HTTPS and set `COOKIE_SECURE=1` when deployed behind HTTPS.
- Configure `ADMIN_PASSWORD` before starting the app; the Security Desk login remains disabled if it is missing.
- `database.db` is created automatically on first run. Uploaded photos are stored in `static/uploads/`.
- Back up `database.db` and `static/uploads/` together if you need to preserve demo data.

## Project structure

```text
findora_final/
├── app.py
├── requirements.txt
├── README.md
├── database.db              # created automatically on first run
├── templates/
│   ├── index.html
│   ├── login.html
│   └── security.html
└── static/
    ├── style.css
    ├── script.js
    └── uploads/             # uploaded item photos
```

## Premium upgrade notes

The original three templates, routes, SQLite database and matching algorithm are retained. The interface adds a shared indigo design, live report counts, image preview, accessible labels and reduced-motion support. Pillow validates uploaded image content. A random session secret is used if SECRET_KEY is absent (sessions reset on restart); configure a stable secret for deployment. Cross-origin browser writes are rejected; reverse proxies must preserve the public host and scheme. This is not a complete production security audit: add persistent authentication rate limits and full CSRF tokens before public deployment.

Validation performed: Python compilation, JavaScript syntax checks for all three pages, SQLite integrity check. Flask was unavailable in the build environment and dependency installation failed, so live browser and API tests remain outstanding. No original upload images were supplied. Follow the demo flow above after installation.
