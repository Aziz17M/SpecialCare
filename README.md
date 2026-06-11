# SpecialCare

Plateforme de coordination multi-acteurs pour enfants à besoins spéciaux en Tunisie.

## Setup and Installation

### Prerequisites
- Python 3.11+
- pip

### 1. Clone and enter the project

```bash
cd specialcare
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/macOS
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
copy .env.example .env   # Windows
cp .env.example .env     # Linux/macOS
```

Edit `.env` and set your values. For local development, `USE_SQLITE=True` uses SQLite — no PostgreSQL needed.

### 5. Run migrations

```bash
python manage.py migrate
```

### 6. Load initial data (NeedTypes)

```bash
python manage.py loaddata fixtures/initial_data.json
```

### 7. Create sample users

```bash
python manage.py create_sample_users
```

Email                               Rôle               Type praticien       Mot de passe
------------------------------------------------------------------------------------------
admin@specialcare.tn                Administrateur     —                    admin123
coord@specialcare.tn                Coordinateur       —                    coord123
pract1@specialcare.tn               Praticien          Orthophoniste        pract123
pract2@specialcare.tn               Praticien          Psychologue          pract234
### 8. Start the development server

```bash
python manage.py runserver
```

Visit http://127.0.0.1:8000/accounts/login/

---

## Project Structure

```
specialcare/
├── config/          # settings, urls, wsgi
├── apps/
│   ├── accounts/    # custom User model, roles, auth, AuditLog
│   ├── children/    # Child profiles, NeedType, priority scoring
│   ├── sessions/    # TherapySession
│   ├── plans/       # InterventionPlan
│   ├── alerts/      # Alert model + engine
│   └── dashboard/   # KPI views
├── templates/
├── static/
├── fixtures/
└── requirements.txt
```

## Roles

- **ADMIN** — full access + Django admin
- **COORDINATOR** — manage children, plans, assign practitioners
- **PRACTITIONER** — view/manage only their assigned children and sessions

## Priority Score Formula

```
score = max(0, 120 - age_in_months)   # younger = higher priority
      + sum(need.severity_weight * 10) # per assigned NeedType
      - 20 if status == SUSPENDED
```

## Running Alert Checks

```python
from apps.alerts.engine import run_all_checks
run_all_checks()
```

Wire this to a cron job or Django management command for production use.
