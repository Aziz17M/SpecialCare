from django.urls import path
from . import views

app_name = 'api'

urlpatterns = [
    # Children
    path('children/', views.api_child_list, name='child_list'),
    path('children/create/', views.api_child_create, name='child_create'),
    path('children/<uuid:pk>/', views.api_child_detail, name='child_detail'),
    # Sessions
    path('sessions/', views.api_session_list, name='session_list'),
    path('sessions/create/', views.api_session_create, name='session_create'),
    # Alerts
    path('alerts/', views.api_alert_list, name='alert_list'),
    path('alerts/<uuid:pk>/read/', views.api_alert_mark_read, name='alert_read'),
    # Dashboard
    path('dashboard/kpis/', views.api_dashboard_kpis, name='dashboard_kpis'),
]
