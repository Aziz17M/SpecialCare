from django.urls import path
from . import views

app_name = 'plans'

urlpatterns = [
    path('', views.plan_list, name='list'),
    path('new/', views.plan_create, name='create'),
    path('meeting/', views.coordinator_meeting, name='meeting'),
    path('<uuid:pk>/', views.plan_detail, name='detail'),
    path('<uuid:pk>/validate/', views.plan_validate, name='validate'),
]
