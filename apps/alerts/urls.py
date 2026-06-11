from django.urls import path
from . import views

app_name = 'alerts'

urlpatterns = [
    path('', views.alert_list, name='list'),
    path('mark-all-read/', views.alert_mark_all_read, name='mark_all_read'),
    path('<uuid:pk>/mark-read/', views.alert_mark_read, name='mark_read'),
]
