# SpecialCare — Documentation Technique Complète

> Plateforme de coordination multi-acteurs pour enfants à besoins spéciaux en Tunisie  
> Stack : Django 4.2 · Django REST Framework 3.14 · Python 3.11+ · SQLite (dev) / PostgreSQL (prod)

---

## Table des matières

1. [Vue d'ensemble du projet](#1-vue-densemble-du-projet)
2. [Architecture et structure](#2-architecture-et-structure)
3. [Modèles de données](#3-modèles-de-données)
4. [Système d'authentification et rôles](#4-système-dauthentification-et-rôles)
5. [Scénario 1 — Intake et évaluation initiale](#5-scénario-1--intake-et-évaluation-initiale)
6. [Scénario 2 — Suivi multi-acteurs](#6-scénario-2--suivi-multi-acteurs)
7. [Cas d'échec (Failure Injection)](#7-cas-déchec-failure-injection)
8. [Moteur d'alertes](#8-moteur-dalertes)
9. [Scoring de priorité](#9-scoring-de-priorité)
10. [API REST](#10-api-rest)
11. [Sécurité](#11-sécurité)
12. [Journal d'audit (AuditLog)](#12-journal-daudit-auditlog)
13. [Import CSV en masse](#13-import-csv-en-masse)
14. [Export de données](#14-export-de-données)
15. [Interface utilisateur](#15-interface-utilisateur)
16. [Configuration et déploiement](#16-configuration-et-déploiement)
17. [Commandes de gestion](#17-commandes-de-gestion)
18. [Tests recommandés](#18-tests-recommandés)
19. [Références de code](#19-références-de-code)

---

## 1. Vue d'ensemble du projet

SpecialCare est une application web Django conçue pour coordonner la prise en charge d'enfants à besoins spéciaux en Tunisie. Elle met en relation trois types d'acteurs — praticiens, coordinateurs et administrateurs — autour de dossiers enfants centralisés.

### Problème résolu

Avant SpecialCare, le suivi d'un enfant (orthophonie, psychologie, kinésithérapie) était fragmenté entre plusieurs intervenants sans vision commune. SpecialCare centralise :
- les profils enfants avec scoring de priorité automatique
- les séances de thérapie avec détection des absences répétées
- les plans d'intervention avec workflow de validation
- les alertes en temps réel pour les situations critiques

### Technologies utilisées

| Composant | Technologie | Version |
|-----------|-------------|---------|
| Framework | Django | 4.2.13 |
| API REST | Django REST Framework | 3.14.0 |
| Base de données (dev) | SQLite | — |
| Base de données (prod) | PostgreSQL | 14+ |
| Variables d'environnement | python-decouple | 3.8 |
| PDF export | reportlab | optionnel |
| Frontend | Bootstrap 5.3 + Inter Font | CDN |

---

## 2. Architecture et structure

```
specialcare/
├── config/                  # Configuration centrale
│   ├── settings.py          # Paramètres Django, BDD, DRF
│   ├── urls.py              # Routage racine + handlers d'erreur
│   └── wsgi.py              # Point d'entrée WSGI
│
├── apps/
│   ├── accounts/            # Utilisateurs, rôles, authentification, AuditLog
│   ├── children/            # Profils enfants, NeedType, import CSV
│   ├── sessions/            # Séances de thérapie
│   ├── plans/               # Plans d'intervention
│   ├── alerts/              # Modèle Alert, engine, services
│   ├── dashboard/           # KPIs, export CSV/PDF
│   └── api/                 # Endpoints REST
│
├── templates/               # Templates HTML Bootstrap 5
│   ├── base.html
│   ├── accounts/login.html
│   ├── children/{list,detail,form,bulk_import,import_result}.html
│   ├── sessions/{list,detail,form}.html
│   ├── plans/{list,detail,form,meeting}.html
│   ├── alerts/list.html
│   ├── dashboard/{index,practitioner}.html
│   └── errors/{403,404,500}.html
│
├── static/
│   └── samples/malformed_children.csv  # CSV de test avec erreurs intentionnelles
│
├── fixtures/
│   └── initial_data.json    # 5 NeedTypes initiaux
│
├── .env                     # Variables d'environnement (non versionné)
├── .env.example             # Modèle de configuration
├── requirements.txt
└── manage.py
```

### Routage principal (`config/urls.py`)

```python
handler403 = 'apps.accounts.views.error_403'
handler404 = 'apps.accounts.views.error_404'
handler500 = 'apps.accounts.views.error_500'

urlpatterns = [
    path('', lambda request: redirect('dashboard:index'), name='home'),
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('children/', include('apps.children.urls')),
    path('sessions/', include('apps.sessions.urls')),
    path('plans/', include('apps.plans.urls')),
    path('alerts/', include('apps.alerts.urls')),
    path('dashboard/', include('apps.dashboard.urls')),
    path('api/', include('apps.api.urls')),
]
```

---

## 3. Modèles de données

### 3.1 User (`apps/accounts/models.py`)

Modèle étendu depuis `AbstractUser` avec un champ `role` et `practitioner_type`.

```python
class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN        = 'ADMIN',        'Administrateur'
        COORDINATOR  = 'COORDINATOR',  'Coordinateur'
        PRACTITIONER = 'PRACTITIONER', 'Praticien'

    class PractitionerType(models.TextChoices):
        ORTHOPHONISTE    = 'orthophoniste',    'Orthophoniste'
        PSYCHOLOGUE      = 'psychologue',       'Psychologue'
        KINESITHERAPEUTE = 'kinesitherapeute',  'Kinésithérapeute'
        ERGOTHERAPEUTE   = 'ergotherapeute',    'Ergothérapeute'
        EDUCATEUR        = 'educateur',         'Éducateur spécialisé'

    role             = models.CharField(max_length=20, choices=Role.choices)
    practitioner_type = models.CharField(max_length=30, blank=True)

    @property
    def is_admin(self):        return self.role == self.Role.ADMIN
    @property
    def is_coordinator(self):  return self.role == self.Role.COORDINATOR
    @property
    def is_practitioner(self): return self.role == self.Role.PRACTITIONER
```

**Paramètre clé** : `AUTH_USER_MODEL = 'accounts.User'` dans `settings.py`.

---

### 3.2 Child (`apps/children/models.py`)

Dossier principal d'un enfant.

```python
class Child(models.Model):
    class Status(models.TextChoices):
        NEW              = 'NEW',              'Nouveau'
        UNDER_EVALUATION = 'UNDER_EVALUATION', 'En évaluation'
        PLAN_ACTIVE      = 'PLAN_ACTIVE',      'Plan actif'
        IN_FOLLOW_UP     = 'IN_FOLLOW_UP',     'En suivi'
        SUSPENDED        = 'SUSPENDED',        'Suspendu'
        CLOSED           = 'CLOSED',           'Clôturé'

    id         = models.UUIDField(primary_key=True, default=uuid.uuid4)
    first_name = models.CharField(max_length=100)
    last_name  = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    gender     = models.CharField(max_length=1, choices=Gender.choices)
    governorate = models.CharField(max_length=30, choices=GOVERNORATES)  # 24 gouvernorats
    needs      = models.ManyToManyField(NeedType, related_name='children')
    assigned_practitioners = models.ManyToManyField(
        'accounts.User',
        limit_choices_to={'role': 'PRACTITIONER'},
        blank=True,
    )
    status         = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    priority_score = models.IntegerField(null=True, blank=True)  # calculé automatiquement
```

**Validation** (`clean()`): age entre 0 et 18 ans.

---

### 3.3 NeedType (`apps/children/models.py`)

Catalogue des types de besoins avec poids de sévérité.

```python
class NeedType(models.Model):
    name            = models.CharField(max_length=100, unique=True)
    description     = models.TextField(blank=True)
    severity_weight = models.IntegerField(default=1)  # 1=Léger, 2=Modéré, 3=Sévère
```

**Données initiales** (fixture `initial_data.json`) :

| Nom | Poids |
|-----|-------|
| Autisme | 3 |
| Dyslexie | 1 |
| Trouble du langage | 2 |
| Handicap moteur | 3 |
| TDAH | 2 |

---

### 3.4 TherapySession (`apps/sessions/models.py`)

```python
class TherapySession(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Planifiée'
        COMPLETED = 'COMPLETED', 'Complétée'
        MISSED    = 'MISSED',    'Manquée'
        CANCELLED = 'CANCELLED', 'Annulée'

    id           = models.UUIDField(primary_key=True, default=uuid.uuid4)
    child        = models.ForeignKey('children.Child', on_delete=models.CASCADE)
    practitioner = models.ForeignKey('accounts.User',
                                     limit_choices_to={'role': 'PRACTITIONER'})
    session_date = models.DateField()
    session_type = models.ForeignKey('children.NeedType', null=True)
    status       = models.CharField(...)
    notes        = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)

    def clean(self):
        # Règle 1: enfant clôturé → interdit
        if self.child.status == 'CLOSED':
            raise ValidationError('Impossible de créer une séance pour un enfant clôturé.')
        # Règle 2: pas plus de 30 jours dans le futur
        if (self.session_date - today).days > 30:
            raise ValidationError({'session_date': '...'})
```

---

### 3.5 InterventionPlan (`apps/plans/models.py`)

```python
class InterventionPlan(models.Model):
    class Status(models.TextChoices):
        DRAFT     = 'DRAFT',     'Brouillon'
        VALIDATED = 'VALIDATED', 'Validé'
        ACTIVE    = 'ACTIVE',    'Actif'
        COMPLETED = 'COMPLETED', 'Complété'

    id           = models.UUIDField(primary_key=True, default=uuid.uuid4)
    child        = models.ForeignKey('children.Child', ...)
    created_by   = models.ForeignKey('accounts.User', related_name='created_plans',
                                     limit_choices_to={'role__in': ['COORDINATOR', 'ADMIN']})
    validated_by = models.ForeignKey('accounts.User', null=True, blank=True)
    validated_at = models.DateTimeField(null=True, blank=True)
    status       = models.CharField(...)
    objectives   = models.TextField()
    start_date   = models.DateField()
    end_date     = models.DateField()

    def clean(self):
        # end_date doit être après start_date
        if self.end_date <= self.start_date:
            raise ValidationError({'end_date': '...'})
```

---

### 3.6 Alert (`apps/alerts/models.py`)

```python
class Alert(models.Model):
    class AlertType(models.TextChoices):
        MISSED_SESSIONS    = 'MISSED_SESSIONS'
        PLAN_EXPIRING      = 'PLAN_EXPIRING'
        UNAUTHORIZED_ACCESS = 'UNAUTHORIZED_ACCESS'
        VALIDATION_REQUIRED = 'VALIDATION_REQUIRED'
        INACTIVITY         = 'INACTIVITY'

    class Severity(models.TextChoices):
        LOW    = 'LOW',    'Faible'
        MEDIUM = 'MEDIUM', 'Moyen'
        HIGH   = 'HIGH',   'Élevé'

    id           = models.UUIDField(primary_key=True, default=uuid.uuid4)
    child        = models.ForeignKey('children.Child', ...)
    alert_type   = models.CharField(...)
    severity     = models.CharField(...)
    message      = models.TextField()
    triggered_by = models.CharField(max_length=100, default='system')
    is_read      = models.BooleanField(default=False)
    created_at   = models.DateTimeField(auto_now_add=True)
```

---

### 3.7 AuditLog (`apps/accounts/models.py`)

Traçabilité complète de toutes les actions sensibles.

```python
class AuditLog(models.Model):
    id           = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user         = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    action       = models.CharField(max_length=50)  # LOGIN, VIEW_CHILD, CREATE_SESSION...
    target_model = models.CharField(max_length=50)
    target_id    = models.CharField(max_length=100)
    result       = models.CharField(choices=[('SUCCESS','Succès'),('FAILURE','Échec')])
    reason       = models.TextField(blank=True)
    ip_address   = models.GenericIPAddressField(null=True)
    timestamp    = models.DateTimeField(auto_now_add=True)
```

**Actions tracées** : `LOGIN`, `LOGOUT`, `VIEW_CHILD`, `CREATE_CHILD`, `UPDATE_CHILD`, `CREATE_SESSION`, `UPDATE_SESSION`, `VALIDATE_PLAN`, `CREATE_PLAN`, `EXPORT_REPORT`, `ACCESS_DENIED`, `STATUS_TRANSITION`, `VALIDATION_FAILED`, `BULK_IMPORT_ROW_FAILED`, `COORDINATION_MEETING`.

---

## 4. Système d'authentification et rôles

### 4.1 Authentification par session

Django sessions natives (pas de JWT). La vue `login_view` dans `apps/accounts/views.py` :

```python
def login_view(request):
    if request.method == 'POST':
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            AuditLog.objects.create(user=user, action='LOGIN', result='SUCCESS', ...)
            return _role_redirect(user)  # redirige selon le rôle
        else:
            AuditLog.objects.create(action='LOGIN', result='FAILURE', reason=f'...')
            messages.error(request, 'Identifiants invalides.')

def _role_redirect(user):
    if user.is_admin or user.is_coordinator:
        return redirect('dashboard:index')       # /dashboard/
    return redirect('dashboard:practitioner')    # /dashboard/practitioner/
```

### 4.2 Classes de permission DRF (`apps/accounts/permissions.py`)

```python
class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_admin

class IsCoordinator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_coordinator

class IsAdminOrCoordinator(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_admin or request.user.is_coordinator
        )

class IsPractitioner(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_practitioner
```

### 4.3 Décorateurs de vues

```python
def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('accounts:login')
            if request.user.role not in roles:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator

# Usage:
@coordinator_required        # = role_required('COORDINATOR', 'ADMIN')
def child_create(request): ...

@admin_required              # = role_required('ADMIN')
def admin_only_view(request): ...
```

### 4.4 Matrice des permissions

| Action | ADMIN | COORDINATOR | PRACTITIONER |
|--------|-------|-------------|--------------|
| Voir tous les enfants | ✅ | ✅ | ❌ (ses enfants seulement) |
| Créer/modifier un enfant | ✅ | ✅ | ❌ |
| Assigner praticiens | ✅ | ✅ | ❌ |
| Transitions de statut | ✅ | ✅ | ❌ |
| Créer séances | ✅ | ✅ | ✅ (ses enfants seulement) |
| Valider plan | ✅ | ✅ | ❌ |
| Voir journal d'audit | ✅ | ✅ | ❌ |
| Accès Django Admin | ✅ | ❌ | ❌ |
| Export CSV/PDF | ✅ | ✅ | ❌ |
| Import CSV | ✅ | ✅ | ❌ |

### 4.5 Comptes de démonstration

| Email | Mot de passe | Rôle | Type |
|-------|-------------|------|------|
| admin@specialcare.tn | admin123 | Administrateur | — |
| coord@specialcare.tn | coord123 | Coordinateur | — |
| pract1@specialcare.tn | pract123 | Praticien | Orthophoniste |
| pract2@specialcare.tn | pract234 | Praticien | Psychologue |

Créés via : `python manage.py create_sample_users`

---

## 5. Scénario 1 — Intake et évaluation initiale

### 5.1 Création d'un dossier enfant

**Vue** : `child_create` dans `apps/children/views.py`  
**URL** : `POST /children/new/`  
**Accès** : Coordinateur + Admin uniquement (`@coordinator_required`)

```python
@login_required
@coordinator_required
def child_create(request):
    form = ChildForm(request.POST)
    if form.is_valid():
        child = form.save(commit=False)
        child.created_by = request.user
        child.status = Child.Status.NEW          # statut initial forcé à NEW
        child.save()
        form.save_m2m()
        # notification aux praticiens éventuellement assignés dès la création
        for practitioner in child.assigned_practitioners.all():
            notify_practitioner_assigned(child, practitioner, request.user)
        _log(request, 'CREATE_CHILD', child.pk)  # AuditLog SUCCESS
    else:
        _log(request, 'CREATE_CHILD', '', 'FAILURE', str(form.errors.as_text()))
```

**Validations du formulaire** (`apps/children/forms.py`) :
- Au moins un `NeedType` sélectionné
- Date de naissance : âge entre 0 et 18 ans
- Gouvernorat parmi les 24 gouvernorats tunisiens

---

### 5.2 Liste avec filtres et tri

**Vue** : `child_list`  
**URL** : `GET /children/?status=NEW&governorate=tunis&need=1&practitioner=5`

```python
@login_required
def child_list(request):
    if user.is_admin or user.is_coordinator:
        qs = Child.objects.prefetch_related('needs', 'assigned_practitioners').all()
    else:
        qs = user.assigned_children.prefetch_related('needs').all()
    # filtres GET
    if status_filter: qs = qs.filter(status=status_filter)
    if gov_filter:    qs = qs.filter(governorate=gov_filter)
    if need_filter:   qs = qs.filter(needs__id=need_filter)
    if pract_filter:  qs = qs.filter(assigned_practitioners__id=pract_filter)
    qs = qs.order_by('-priority_score')  # tri par priorité décroissante
```

**Code couleur de priorité dans le template** :
```html
{% if child.priority_score > 80 %}
  <span class="priority-high">↑ {{ child.priority_score }}</span>
{% elif child.priority_score > 50 %}
  <span class="priority-medium">– {{ child.priority_score }}</span>
{% else %}
  <span class="priority-low">↓ {{ child.priority_score }}</span>
{% endif %}
```

---

### 5.3 Transitions de statut

**Vue** : `child_update` + `_handle_transition`  
**URL** : `POST /children/<uuid>/edit/` avec `transition=<key>`

Le workflow de statut est un graphe dirigé. Chaque transition est un bouton distinct (pas de dropdown libre) :

```
NEW ──────────────────► UNDER_EVALUATION
                              │
                              ▼ (si plan validé existe)
                         PLAN_ACTIVE
                              │
                              ▼
                         IN_FOLLOW_UP
                              │
                              ▼
                           CLOSED
        
Tout statut (sauf SUSPENDED/CLOSED) ──► SUSPENDED
```

```python
def _handle_transition(request, child, transition):
    if transition == 'activate_plan' and child.status == 'UNDER_EVALUATION':
        # Vérifie l'existence d'un plan validé
        has_validated = child.intervention_plans.filter(status='VALIDATED').exists()
        if not has_validated:
            _log(request, 'VALIDATION_FAILED', pk, 'FAILURE', '...')
            messages.error(request, 'Impossible d\'activer le plan...')
            return redirect('children:update', pk=pk)
        child.status = 'PLAN_ACTIVE'
        child.save()
        _log(request, 'STATUS_TRANSITION', pk, reason='UNDER_EVALUATION → PLAN_ACTIVE')
```

---

### 5.4 Vue détail avec onglets

**Vue** : `child_detail`  
**URL** : `GET /children/<uuid>/?tab=sessions`

La vue retourne en contexte : `sessions`, `plans`, `alerts`, `audit_logs`, `breakdown` (décomposition du score).

5 onglets : **Profil | Séances | Plans | Alertes | Journal d'audit** (audit visible coordinateur/admin seulement).

---

## 6. Scénario 2 — Suivi multi-acteurs

### 6.1 Création de séance

**Vue** : `session_create` dans `apps/sessions/views.py`  
**URL** : `POST /sessions/new/`

```python
@login_required
def session_create(request):
    form = TherapySessionForm(request.POST, user=user)
    if form.is_valid():
        session = form.save(commit=False)
        if user.is_practitioner:
            session.practitioner = user           # praticien = utilisateur courant
        session.save()
        _log(request, 'CREATE_SESSION', 'TherapySession', session.pk)
```

**Formulaire dynamique** (`apps/sessions/forms.py`) : si l'utilisateur est praticien, `child` est limité à `user.assigned_children`, et le champ `practitioner` est masqué.

---

### 6.2 Validation d'un plan → notification

**Vue** : `plan_validate` dans `apps/plans/views.py`  
**URL** : `POST /plans/<uuid>/validate/`

```python
@login_required
@coordinator_required
def plan_validate(request, pk):
    plan.status       = InterventionPlan.Status.VALIDATED
    plan.validated_by = request.user
    plan.validated_at = timezone.now()
    plan.save()
    _log(request, 'VALIDATE_PLAN', pk)
    # Notification in-app à tous les praticiens assignés
    notify_practitioners_plan_validated(plan)
    messages.success(request, 'Plan validé. Les praticiens assignés ont été notifiés.')
```

```python
# apps/alerts/services.py
def notify_practitioners_plan_validated(plan):
    for practitioner in plan.child.assigned_practitioners.all():
        Alert.objects.create(
            child=plan.child,
            alert_type=Alert.AlertType.VALIDATION_REQUIRED,
            severity=Alert.Severity.MEDIUM,
            message=f'Le plan de {plan.child} a été validé par {plan.validated_by}.',
            triggered_by=str(plan.validated_by),
        )
```

---

### 6.3 Assignation d'un praticien → notification

Lors de la mise à jour d'un dossier enfant, le coordinateur peut ajouter des praticiens. La détection se fait par comparaison avant/après :

```python
# apps/children/views.py → child_update
practitioners_before = set(child.assigned_practitioners.values_list('pk', flat=True))
form.save()
practitioners_after  = set(child.assigned_practitioners.values_list('pk', flat=True))
newly_assigned       = practitioners_after - practitioners_before

for pract_pk in newly_assigned:
    practitioner = User.objects.get(pk=pract_pk)
    notify_practitioner_assigned(child, practitioner, request.user)
```

```python
# apps/alerts/services.py
def notify_practitioner_assigned(child, practitioner, assigned_by):
    # idempotent : pas de doublon si alerte non lue existe déjà
    exists = Alert.objects.filter(
        child=child,
        alert_type=Alert.AlertType.VALIDATION_REQUIRED,
        is_read=False,
        triggered_by=str(assigned_by),
        message__contains=str(practitioner),
    ).exists()
    if not exists:
        Alert.objects.create(
            child=child,
            alert_type=Alert.AlertType.VALIDATION_REQUIRED,
            severity=Alert.Severity.MEDIUM,
            message=f'Vous avez été assigné(e) à {child} par {assigned_by}.',
            triggered_by=str(assigned_by),
        )
```

---

### 6.4 Réunion de coordination

**Vue** : `coordinator_meeting` dans `apps/plans/views.py`  
**URL** : `POST /plans/meeting/`

Le coordinateur sélectionne un enfant et une date. Une alerte est créée pour chaque praticien assigné.

```python
@coordinator_required
def coordinator_meeting(request):
    practitioners = child.assigned_practitioners.all()
    if not practitioners.exists():
        messages.error(request, 'Aucun praticien assigné à cet enfant.')
        return ...  # affiche erreur inline sans redirection
    for practitioner in practitioners:
        Alert.objects.create(
            child=child,
            alert_type=Alert.AlertType.VALIDATION_REQUIRED,
            message=f'Réunion de coordination le {meeting_date} pour {child}.',
            triggered_by=request.user.email,
        )
```

---

## 7. Cas d'échec (Failure Injection)

### Failure 1A — Import CSV malformé

**Vue** : `child_bulk_import`  
**URL** : `POST /children/import/`  
**Fichier de test** : `static/samples/malformed_children.csv`

Le fichier de test contient intentionnellement :
- Date au format `DD/MM/YYYY` au lieu de `YYYY-MM-DD`
- Gouvernorat inexistant (`atlantis`)
- Genre invalide (`X`)
- Âge de plus de 18 ans (né en 2000)
- Besoin inexistant (`Magie noire`)
- Date de naissance vide

```python
# Validation par colonne
try:
    dob = date.fromisoformat(row.get('date_of_birth', ''))
except ValueError:
    row_errors.append('Format de date invalide (attendu YYYY-MM-DD)')

if gov not in VALID_GOVERNORATES:
    row_errors.append(f'Gouvernorat inconnu : "{row.get("governorate")}"')

if bad_needs:
    row_errors.append(f'Besoins inconnus : {", ".join(bad_needs)}')

# Chaque ligne en erreur → AuditLog BULK_IMPORT_ROW_FAILED
AuditLog.objects.create(
    action='BULK_IMPORT_ROW_FAILED',
    result='FAILURE',
    reason=reason,
    ...
)
```

**Résultat affiché** : `X enfants importés, Y lignes ignorées` + tableau détaillé + bouton de téléchargement du rapport d'erreurs CSV.

---

### Failure 1B — Activation de plan sans plan validé

```python
elif transition == 'activate_plan' and child.status == 'UNDER_EVALUATION':
    has_validated = child.intervention_plans.filter(status='VALIDATED').exists()
    if not has_validated:
        _log(request, 'VALIDATION_FAILED', pk, 'FAILURE',
             'Tentative d\'activation sans plan validé')
        messages.error(request,
            'Impossible d\'activer le plan : aucun plan validé n\'existe.')
        return redirect('children:update', pk=pk)  # reste sur la même page
```

→ Erreur inline, pas de redirection. Log d'audit avec `result=FAILURE`.

---

### Failure 2A — Praticien non assigné (URL manipulation)

Vérification en deux temps dans `session_create` :

```python
# Étape 1 : vérification du paramètre GET child_id (accès direct via URL)
prefill_child_id = request.GET.get('child_id') or request.POST.get('child_id')
if prefill_child_id and user.is_practitioner:
    target_child = Child.objects.get(pk=prefill_child_id)
    if target_child not in user.assigned_children.all():
        _log(request, 'ACCESS_DENIED', 'Child', prefill_child_id, 'FAILURE',
             'Practitioner not assigned')
        return render(request, 'errors/403.html',
                      {'message': 'Vous n\'êtes pas assigné à cet enfant.'}, status=403)

# Étape 2 : vérification POST (manipulation du formulaire)
if user.is_practitioner and session.child not in user.assigned_children.all():
    _log(request, 'ACCESS_DENIED', 'Child', str(session.child.pk), 'FAILURE', ...)
    return render(request, 'errors/403.html', ..., status=403)
```

**Idem dans l'API REST** (`apps/api/views.py`) :

```python
if user.is_practitioner and child not in user.assigned_children.all():
    _log(user, 'ACCESS_DENIED', 'Child', str(child.pk), 'FAILURE',
         'Practitioner not assigned', request.META.get('REMOTE_ADDR'))
    return api_error('ACCESS_DENIED', 'Vous n\'êtes pas assigné à cet enfant.', status=403)
```

---

### Failure 2B — Séance sur dossier clôturé

```python
if session.child.status == 'CLOSED':
    _log(request, 'CREATE_SESSION', 'TherapySession', '', 'FAILURE',
         f'Tentative de séance sur dossier clôturé: {session.child}')
    form.add_error('child', 'Impossible de créer une séance pour un dossier clôturé.')
    return render(request, 'sessions/form.html', {'form': form, 'action': 'Créer'})
```

Aussi renforcé au niveau du modèle (`TherapySession.clean()`) et du sérialiseur DRF (`TherapySessionSerializer.validate()`).

---

### Failure 2C — Réunion sans praticiens assignés

```python
practitioners = child.assigned_practitioners.all()
if not practitioners.exists():
    messages.error(request, 'Aucun praticien assigné à cet enfant.')
    return render(request, 'plans/meeting.html',
                  {'children': ..., 'selected_child': child})  # reste sur la page
```

Erreur affichée inline, pas de création d'alerte.

---

## 8. Moteur d'alertes

Le système d'alertes est divisé en deux composants :

### 8.1 Services temps réel (`apps/alerts/services.py`)

Appelés directement depuis les vues lors d'événements spécifiques.

#### `check_missed_sessions_alert(child_id)`
Déclenché après chaque mise à jour de séance à `MISSED`.

```python
def check_missed_sessions_alert(child_id):
    last_five = TherapySession.objects.filter(child=child).order_by('-session_date')[:5]
    consecutive_missed = 0
    for session in last_five:
        if session.status == 'MISSED':
            consecutive_missed += 1
        else:
            break  # arrêt à la première séance non-manquée
    if consecutive_missed >= 2:
        # évite les doublons
        if not Alert.objects.filter(child=child, alert_type='MISSED_SESSIONS',
                                    is_read=False).exists():
            Alert.objects.create(
                alert_type=Alert.AlertType.MISSED_SESSIONS,
                severity=Alert.Severity.HIGH,
                message=f'2 séances consécutives manquées pour {child}.',
            )
```

#### `check_plan_expiring_alert()`
Plans expirant dans 7 jours → alerte MEDIUM.

#### `notify_practitioner_assigned(child, practitioner, assigned_by)`
Alerte d'assignation pour le praticien concerné.

#### `notify_practitioners_plan_validated(plan)`
Alerte à tous les praticiens quand un plan est validé.

---

### 8.2 Engine de batch (`apps/alerts/engine.py`)

Utilisé par la commande `check_alerts`. Fonctions idempotentes (utilise `get_or_create`).

```python
def check_missed_sessions():
    """2+ séances manquées dans les 30 derniers jours."""
    cutoff = timezone.now().date() - timedelta(days=30)
    for child in Child.objects.exclude(status__in=['CLOSED', 'SUSPENDED']):
        missed = TherapySession.objects.filter(
            child=child, status='MISSED', session_date__gte=cutoff).count()
        if missed >= 2:
            Alert.objects.get_or_create(
                child=child, alert_type='MISSED_SESSIONS', is_read=False,
                defaults={'severity': 'HIGH', 'message': f'...', 'triggered_by': 'system'}
            )

def check_expiring_plans():
    """Plans expirant dans 14 jours."""
    ...

def check_inactivity():
    """Enfants IN_FOLLOW_UP sans séance depuis 60 jours."""
    ...

def run_all_checks():
    check_missed_sessions()
    check_expiring_plans()
    check_inactivity()
```

**Exécution** : `python manage.py check_alerts`

---

## 9. Scoring de priorité

### Formule (`apps/children/services.py`)

```python
def compute_priority_score(child):
    # Composante âge : plus l'enfant est jeune, plus le score est élevé
    age_months = int(delta.days / 30.44)
    age_score  = max(0, 120 - age_months)   # score max pour nourrissons

    # Composante besoins : poids × 10 par NeedType
    needs_score = sum(need.severity_weight * 10 for need in child.needs.all())

    # Pénalité statut suspendu
    status_score = -20 if child.status == 'SUSPENDED' else 0

    total = age_score + needs_score + status_score
    return total, breakdown_dict
```

**Exemples de calcul** :

| Enfant | Âge | Besoins | Statut | Score |
|--------|-----|---------|--------|-------|
| 6 mois, Autisme | 6 mois → +114 | Autisme(3)×10=+30 | NEW | **144** |
| 10 ans, TDAH | 120 mois → +0 | TDAH(2)×10=+20 | — | **20** |
| 2 ans, Autisme+Handicap moteur | 24 mois → +96 | 30+30=+60 | SUSPENDED | **136** |

### Mise à jour automatique

Signal `post_save` sur `Child` + signal `m2m_changed` sur `Child_needs` :

```python
# apps/children/signals.py
@receiver(post_save, sender='children.Child')
def child_post_save(sender, instance, **kwargs):
    score, _ = compute_priority_score(instance)
    Child.objects.filter(pk=instance.pk).update(priority_score=score)

@receiver(m2m_changed, sender='children.Child_needs')
def child_needs_changed(sender, instance, action, **kwargs):
    if action in ('post_add', 'post_remove', 'post_clear'):
        _update_score(instance)
```

---

## 10. API REST

### Configuration DRF (`config/settings.py`)

```python
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}
```

L'API utilise l'authentification par **session Django** (même cookie que l'interface web). Pas de JWT.

### Endpoints disponibles (`apps/api/urls.py`)

| Méthode | URL | Permission | Description |
|---------|-----|-----------|-------------|
| GET | `/api/children/` | Authentifié | Liste des enfants (filtrée par rôle) |
| GET | `/api/children/<uuid>/` | Authentifié | Détail + score breakdown |
| POST | `/api/children/create/` | Coordinator/Admin | Créer un enfant |
| GET | `/api/sessions/` | Authentifié | Liste des séances |
| POST | `/api/sessions/create/` | Authentifié | Créer une séance |
| GET | `/api/alerts/` | Authentifié | Liste des alertes |
| POST | `/api/alerts/<uuid>/read/` | Authentifié | Marquer comme lue |
| GET | `/api/dashboard/kpis/` | Coordinator/Admin | KPIs temps réel |

### Sérialiseurs (`apps/api/serializers.py`)

#### ChildSerializer

```python
class ChildSerializer(serializers.ModelSerializer):
    needs                       = NeedTypeSerializer(many=True, read_only=True)
    need_ids                    = PrimaryKeyRelatedField(many=True, write_only=True, source='needs')
    assigned_practitioners_emails = SerializerMethodField()
    priority_score_breakdown    = SerializerMethodField()
    status_display              = CharField(source='get_status_display', read_only=True)
    governorate_display         = CharField(source='get_governorate_display', read_only=True)

    def get_priority_score_breakdown(self, obj):
        _, breakdown = compute_priority_score(obj)
        return breakdown   # retourne le détail âge + besoins + statut

    def validate_needs(self, value):
        if not value:
            raise serializers.ValidationError('Au moins un type de besoin est requis.')
        return value
```

**Exemple de réponse GET `/api/children/<uuid>/`** :
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "first_name": "Ahmed",
  "last_name": "Ben Ali",
  "date_of_birth": "2020-03-15",
  "gender": "M",
  "governorate": "tunis",
  "governorate_display": "Tunis",
  "status": "PLAN_ACTIVE",
  "status_display": "Plan actif",
  "priority_score": 124,
  "priority_score_breakdown": {
    "age": {"age_months": 74, "score": 46, "label": "74 mois → +46 pts"},
    "needs": {"score": 30, "detail": ["Autisme (poids 3) → +30 pts"]},
    "status": {"score": 0, "label": "Statut PLAN_ACTIVE → 0 pts"},
    "total": 76
  },
  "needs": [{"id": 1, "name": "Autisme", "severity_weight": 3}],
  "assigned_practitioners_emails": ["pract1@specialcare.tn"]
}
```

#### TherapySessionSerializer

Validation intégrée :
```python
def validate(self, data):
    child = data.get('child')
    if child and child.status == 'CLOSED':
        raise serializers.ValidationError('Impossible de créer une séance pour un dossier clôturé.')
    session_date = data.get('session_date')
    if session_date and (session_date - today).days > 30:
        raise serializers.ValidationError({'session_date': 'Max 30 jours dans le futur.'})
    return data
```

### Permissions API (`apps/api/permissions.py`)

```python
class IsCoordinatorOrAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and (
            request.user.is_coordinator or request.user.is_admin
        )

def api_error(code, message, field=None, status=403):
    """Helper pour retourner des erreurs structurées."""
    return Response({'error': code, 'message': message, 'field': field}, status=status)
```

**Format d'erreur standard** :
```json
{
  "error": "ACCESS_DENIED",
  "message": "Vous n'êtes pas assigné à cet enfant.",
  "field": null
}
```

---

## 11. Sécurité

### 11.1 Protection CSRF

Toutes les vues POST utilisent `{% csrf_token %}`. Configuré dans `MIDDLEWARE` :
```python
'django.middleware.csrf.CsrfViewMiddleware',
```

### 11.2 Protection contre les accès non autorisés

**Trois niveaux** :

1. **Décorateur de vue** : `@coordinator_required`, `@login_required`
2. **Vérification dans la vue** : comparaison explicite `child not in user.assigned_children.all()`
3. **Formulaire** : `ChildForm` limite les queryset selon l'utilisateur

```python
# Niveau 1 — décorateur
@login_required
@coordinator_required
def child_create(request): ...

# Niveau 2 — vérification objet
if user.is_practitioner and child not in user.assigned_children.all():
    _log(request, 'ACCESS_DENIED', ...)
    raise PermissionDenied

# Niveau 3 — formulaire
if user.is_practitioner:
    self.fields['child'].queryset = user.assigned_children.exclude(status='CLOSED')
```

### 11.3 Protection contre la manipulation d'URL

La vue `session_create` vérifie le paramètre `child_id` passé en GET **ET** la valeur soumise en POST :

```python
# Vérification GET (accès direct)
prefill_child_id = request.GET.get('child_id')
if prefill_child_id and user.is_practitioner:
    if target_child not in user.assigned_children.all():
        return render(..., status=403)  # HTTP 403 explicite

# Vérification POST (manipulation formulaire)
if user.is_practitioner and session.child not in user.assigned_children.all():
    return render(..., status=403)
```

### 11.4 Traçage des accès non autorisés

Chaque tentative d'accès non autorisé génère une entrée `AuditLog` avec `result=FAILURE` :

```python
_log(request, 'ACCESS_DENIED', 'Child', pk, 'FAILURE', 'Practitioner not assigned')
```

### 11.5 Validation des données

| Validation | Où |
|------------|-----|
| Âge 0–18 ans | `Child.clean()`, `ChildForm.clean_date_of_birth()` |
| NeedType requis | `ChildForm.clean_needs()`, `ChildSerializer.validate_needs()` |
| Date séance +30j max | `TherapySession.clean()`, `TherapySessionForm.clean_session_date()`, `TherapySessionSerializer.validate()` |
| Enfant clôturé → pas de séance | `TherapySession.clean()`, vue, sérialiseur |
| end_date > start_date | `InterventionPlan.clean()`, `InterventionPlanForm.clean()` |
| Activation plan sans plan validé | `_handle_transition()` |

### 11.6 Variables d'environnement

Aucune donnée sensible dans le code. Tout est via `python-decouple` :

```python
# config/settings.py
SECRET_KEY = config('SECRET_KEY')          # obligatoire
DEBUG      = config('DEBUG', cast=bool)    # False en prod
DB_PASSWORD = config('DB_PASSWORD')        # jamais dans le code
```

---

## 12. Journal d'audit (AuditLog)

Toutes les actions sensibles sont tracées avec :
- `user` : qui a agi (null pour les actions système)
- `action` : code d'action
- `target_model` / `target_id` : objet concerné
- `result` : SUCCESS ou FAILURE
- `reason` : explication en cas d'échec
- `ip_address` : adresse IP du client
- `timestamp` : date/heure auto

### Actions tracées

| Code | Description | Résultat possible |
|------|-------------|------------------|
| `LOGIN` | Connexion | SUCCESS / FAILURE |
| `LOGOUT` | Déconnexion | SUCCESS |
| `VIEW_CHILD` | Consultation dossier | SUCCESS / FAILURE |
| `CREATE_CHILD` | Création dossier | SUCCESS / FAILURE |
| `UPDATE_CHILD` | Modification dossier | SUCCESS / FAILURE |
| `STATUS_TRANSITION` | Changement de statut | SUCCESS |
| `VALIDATION_FAILED` | Activation plan sans plan validé | FAILURE |
| `CREATE_SESSION` | Création séance | SUCCESS / FAILURE |
| `UPDATE_SESSION` | Modification séance | SUCCESS / FAILURE |
| `CREATE_PLAN` | Création plan | SUCCESS / FAILURE |
| `VALIDATE_PLAN` | Validation plan | SUCCESS |
| `ACCESS_DENIED` | Tentative d'accès non autorisé | FAILURE |
| `BULK_IMPORT_ROW_FAILED` | Ligne CSV invalide | FAILURE |
| `EXPORT_REPORT` | Export CSV ou PDF | SUCCESS |
| `COORDINATION_MEETING` | Création réunion | SUCCESS |

### Consultation dans l'UI

Le journal d'audit d'un enfant est visible dans l'onglet **Audit** de la vue détail (`/children/<uuid>/?tab=audit`), accessible aux coordinateurs et admins uniquement.

---

## 13. Import CSV en masse

**Vue** : `child_bulk_import`  
**URL** : `POST /children/import/`  
**Accès** : Coordinateur + Admin

### Format attendu

```csv
first_name,last_name,date_of_birth,gender,governorate,needs
Ahmed,Ben Ali,2018-03-15,M,tunis,Autisme
Fatma,Trabelsi,2020-06-01,F,sousse,Dyslexie,TDAH
```

### Règles de validation par colonne

| Colonne | Règle | Comportement si invalide |
|---------|-------|--------------------------|
| Colonnes manquantes | Toutes requises | Rejet du fichier entier |
| `date_of_birth` | Format ISO `YYYY-MM-DD` | Ligne ignorée |
| `date_of_birth` | Âge 0–18 ans | Ligne ignorée |
| `gender` | `M` ou `F` | Ligne ignorée |
| `governorate` | Un des 24 gouvernorats | Ligne ignorée |
| `needs` | Noms séparés par virgule, connus | Ligne ignorée |

### Rapport d'erreurs

```python
errors.append({
    'row': row_num,       # numéro de ligne
    'first_name': ...,
    'last_name': ...,
    'reason': 'Gouvernorat inconnu : "atlantis" | Âge hors limites (26.5 ans)',
})
```

Téléchargeable en CSV via `GET /children/import/errors/`.

---

## 14. Export de données

### Export CSV (`/dashboard/export/csv/`)

```python
@coordinator_required
def export_children_csv(request):
    # filtres optionnels : ?governorate=tunis&need=1&status=PLAN_ACTIVE
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="children_export.csv"'
    response.write('\ufeff')   # BOM pour compatibilité Excel
    writer = csv.writer(response)
    writer.writerow(['ID', 'Prénom', 'Nom', 'Date de naissance', 'Genre',
                     'Gouvernorat', 'Statut', 'Score priorité', 'Besoins',
                     'Praticiens assignés', 'Créé le'])
    # ... données + AuditLog(action='EXPORT_REPORT')
```

### Export PDF (`/dashboard/export/pdf/`)

Nécessite `reportlab` (`pip install reportlab`). Génère un rapport avec :
- KPIs clés (enfants actifs, alertes HIGH, séances manquées, plans expirants)
- Répartition par statut
- Résumé des alertes par sévérité

Si `reportlab` n'est pas installé, retourne HTTP 501 avec message d'installation.

---

## 15. Interface utilisateur

### Design system

- **Framework** : Bootstrap 5.3.3 (CDN)
- **Icônes** : Bootstrap Icons 1.11.3 (CDN)
- **Police** : Inter (Google Fonts)
- **Palette** : `#1e1b4b` (sidebar), `#4f46e5` (primary), fond `#f8fafc`

### Sidebar

Role-aware : les liens de coordination (Import CSV, Réunion) sont cachés aux praticiens. Le lien Admin Django n'est visible que pour les admins.

### Badge de cloche

```html
<!-- base.html -->
{% with cnt=user|unread_alerts_count %}
<a href="/alerts/?unread=1" class="alert-bell">
  <i class="bi bi-bell"></i>
  {% if cnt %}<span class="dot"></span>{% endif %}
</a>
{% endwith %}
```

Implémenté via template tag (`apps/alerts/templatetags/alert_tags.py`) :

```python
@register.filter
def unread_alerts_count(user):
    if user.is_practitioner:
        return Alert.objects.filter(
            child__in=user.assigned_children.all(), is_read=False
        ).count()
    return Alert.objects.filter(is_read=False).count()
```

### Pages d'erreur personnalisées

| Erreur | Template | Handler |
|--------|----------|---------|
| 403 | `templates/errors/403.html` | `apps.accounts.views.error_403` |
| 404 | `templates/errors/404.html` | `apps.accounts.views.error_404` |
| 500 | `templates/errors/500.html` | `apps.accounts.views.error_500` |

---

## 16. Configuration et déploiement

### `.env` (développement)

```env
SECRET_KEY=django-insecure-...
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
USE_SQLITE=True
```

### `.env` (production)

```env
SECRET_KEY=<clé-256-bits-aléatoire>
DEBUG=False
ALLOWED_HOSTS=specialcare.example.com
USE_SQLITE=False
DB_ENGINE=django.db.backends.postgresql
DB_NAME=specialcare_db
DB_USER=specialcare_user
DB_PASSWORD=<mot-de-passe-fort>
DB_HOST=localhost
DB_PORT=5432
```

### Installation initiale

```bash
# 1. Installer les dépendances
pip install -r requirements.txt

# 2. Configurer l'environnement
cp .env.example .env
# éditer .env

# 3. Appliquer les migrations
python manage.py migrate

# 4. Charger les données initiales (5 NeedTypes)
python manage.py loaddata fixtures/initial_data.json

# 5. Créer les comptes de démonstration
python manage.py create_sample_users

# 6. Collecter les fichiers statiques (production)
python manage.py collectstatic

# 7. Lancer le serveur
python manage.py runserver
```

### Base de données

Le switch SQLite ↔ PostgreSQL se fait via la variable `USE_SQLITE` :

```python
if USE_SQLITE:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}
else:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': config('DB_NAME'), ...}}
```

---

## 17. Commandes de gestion

### `create_sample_users`

```bash
python manage.py create_sample_users
```

Crée les 4 comptes de démonstration. Idempotente (`get_or_create`).

### `check_alerts`

```bash
python manage.py check_alerts
```

Lance les 3 vérifications du moteur d'alertes :
1. Séances manquées (≥2 dans les 30 derniers jours)
2. Plans expirant dans 7 jours
3. Inactivité (enfants IN_FOLLOW_UP sans séance depuis 60 jours)

**Idempotente** : pas de doublons si exécutée plusieurs fois. À planifier avec `cron` ou `celery-beat` :

```cron
# Exécuter tous les jours à 6h00
0 6 * * * /chemin/vers/venv/bin/python /chemin/vers/manage.py check_alerts
```

---

## 18. Tests recommandés

Le projet ne contient pas encore de suite de tests automatisés. Voici les cas de test prioritaires à implémenter avec `pytest-django` :

### Tests d'authentification

```python
# tests/test_auth.py
def test_login_success(client):
    user = User.objects.create_user('test@sc.tn', password='pass123', role='COORDINATOR')
    response = client.post('/accounts/login/', {'username': 'test@sc.tn', 'password': 'pass123'})
    assert response.status_code == 302
    assert response.url == '/dashboard/'
    assert AuditLog.objects.filter(action='LOGIN', result='SUCCESS').exists()

def test_login_failure_logged(client):
    client.post('/accounts/login/', {'username': 'bad@sc.tn', 'password': 'wrong'})
    assert AuditLog.objects.filter(action='LOGIN', result='FAILURE').exists()
```

### Tests de permission

```python
def test_practitioner_cannot_access_child_update(client, practitioner_user):
    client.force_login(practitioner_user)
    child = Child.objects.first()
    response = client.get(f'/children/{child.pk}/edit/')
    assert response.status_code == 403

def test_practitioner_cannot_access_unassigned_child(client, practitioner_user, unassigned_child):
    """Failure 2A : URL manipulation"""
    client.force_login(practitioner_user)
    response = client.get(f'/sessions/new/?child_id={unassigned_child.pk}')
    assert response.status_code == 403
    assert AuditLog.objects.filter(action='ACCESS_DENIED', result='FAILURE').exists()
```

### Tests de logique métier

```python
def test_priority_score_computation():
    child = Child(date_of_birth=date.today() - timedelta(days=365))
    need = NeedType(severity_weight=3)
    child.needs.add(need)
    score, breakdown = compute_priority_score(child)
    assert score == max(0, 120 - 12) + 30  # 108 + 30 = 138

def test_session_on_closed_child_blocked(client, coordinator_user, closed_child):
    client.force_login(coordinator_user)
    response = client.post('/sessions/new/', {'child': closed_child.pk, ...})
    assert response.status_code == 200  # reste sur le formulaire
    assert TherapySession.objects.count() == 0
    assert AuditLog.objects.filter(action='CREATE_SESSION', result='FAILURE').exists()

def test_activate_plan_without_validated_plan(client, coordinator_user, child):
    client.force_login(coordinator_user)
    child.status = 'UNDER_EVALUATION'
    child.save()
    response = client.post(f'/children/{child.pk}/edit/', {'transition': 'activate_plan'})
    child.refresh_from_db()
    assert child.status == 'UNDER_EVALUATION'  # statut inchangé
    assert AuditLog.objects.filter(action='VALIDATION_FAILED', result='FAILURE').exists()
```

### Tests d'alerte

```python
def test_missed_sessions_alert_created(child, practitioner_user):
    """2 séances consécutives manquées → alerte HIGH"""
    for _ in range(2):
        TherapySession.objects.create(child=child, practitioner=practitioner_user,
                                       session_date=date.today(), status='MISSED')
    check_missed_sessions_alert(child.pk)
    assert Alert.objects.filter(child=child, alert_type='MISSED_SESSIONS',
                                 severity='HIGH').exists()

def test_missed_sessions_alert_no_duplicate(child):
    """Pas de doublon si alerte déjà non lue"""
    Alert.objects.create(child=child, alert_type='MISSED_SESSIONS', is_read=False)
    check_missed_sessions_alert(child.pk)
    assert Alert.objects.filter(child=child, alert_type='MISSED_SESSIONS').count() == 1
```

### Tests API

```python
def test_api_child_list_practitioner_sees_only_assigned(api_client, practitioner_user, child):
    practitioner_user.assigned_children.add(child)
    api_client.force_authenticate(user=practitioner_user)
    response = api_client.get('/api/children/')
    assert response.status_code == 200
    assert len(response.data) == 1
    assert str(response.data[0]['id']) == str(child.pk)

def test_api_session_create_access_denied(api_client, practitioner_user, unassigned_child):
    """Failure 2A via API"""
    api_client.force_authenticate(user=practitioner_user)
    response = api_client.post('/api/sessions/create/', {'child': unassigned_child.pk, ...})
    assert response.status_code == 403
    assert response.data['error'] == 'ACCESS_DENIED'

def test_api_dashboard_kpis_requires_coordinator(api_client, practitioner_user):
    api_client.force_authenticate(user=practitioner_user)
    response = api_client.get('/api/dashboard/kpis/')
    assert response.status_code == 403
```

### Tests d'import CSV

```python
def test_bulk_import_rejects_missing_columns(client, coordinator_user):
    csv_content = b"first_name,last_name\nAhmed,Ben Ali\n"
    client.force_login(coordinator_user)
    response = client.post('/children/import/', {'csv_file': ContentFile(csv_content, 'test.csv')})
    assert 'Colonnes manquantes' in response.content.decode()
    assert Child.objects.count() == 0

def test_bulk_import_skips_invalid_rows(client, coordinator_user):
    # Contenu avec 1 ligne valide + 1 ligne avec gouvernorat invalide
    csv_content = b"first_name,last_name,date_of_birth,gender,governorate,needs\n"
    csv_content += b"Ahmed,Ben Ali,2020-01-01,M,tunis,Autisme\n"
    csv_content += b"Bad,Row,2020-01-01,M,atlantis,Autisme\n"
    ...
    assert imported == 1
    assert len(errors) == 1
    assert AuditLog.objects.filter(action='BULK_IMPORT_ROW_FAILED').count() == 1
```

---

## 19. Références de code

### Index des fichiers clés

| Fichier | Rôle |
|---------|------|
| `apps/accounts/models.py` | Modèle User (rôles) + AuditLog |
| `apps/accounts/permissions.py` | Classes DRF + décorateurs de vues |
| `apps/accounts/views.py` | Login, logout, handlers d'erreur |
| `apps/children/models.py` | Child, NeedType, GOVERNORATES |
| `apps/children/views.py` | CRUD enfants, transitions statut, import CSV |
| `apps/children/forms.py` | ChildForm avec validations |
| `apps/children/services.py` | `compute_priority_score()` |
| `apps/children/signals.py` | Post-save → recalcul du score |
| `apps/sessions/models.py` | TherapySession avec validations |
| `apps/sessions/views.py` | CRUD séances + vérifications sécurité |
| `apps/sessions/forms.py` | TherapySessionForm dynamique |
| `apps/plans/models.py` | InterventionPlan |
| `apps/plans/views.py` | CRUD plans, validation, réunion |
| `apps/alerts/models.py` | Modèle Alert (types, sévérités) |
| `apps/alerts/services.py` | Services temps réel (assignation, plan validé, séances manquées) |
| `apps/alerts/engine.py` | Vérifications batch (cron) |
| `apps/alerts/templatetags/alert_tags.py` | Filtre `unread_alerts_count` |
| `apps/dashboard/views.py` | KPIs, export CSV, export PDF |
| `apps/api/views.py` | Endpoints REST avec contrôle d'accès |
| `apps/api/serializers.py` | Sérialiseurs avec validation |
| `apps/api/permissions.py` | `IsCoordinatorOrAdmin`, `IsPractitioner`, `api_error()` |
| `config/settings.py` | Paramètres Django, DRF, BDD |
| `config/urls.py` | Routage principal + handlers 403/404/500 |
| `fixtures/initial_data.json` | 5 NeedTypes initiaux |
| `static/samples/malformed_children.csv` | CSV de test pour l'import |

---

*Documentation générée pour SpecialCare v1.0 — Django 4.2.13 — Juin 2026*
