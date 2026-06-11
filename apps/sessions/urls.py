from django.urls import path
from . import views

app_name = 'sessions'

urlpatterns = [
    path('', views.session_list, name='list'),
    path('new/', views.session_create, name='create'),
    path('<uuid:pk>/', views.session_detail, name='detail'),
    path('<uuid:pk>/edit/', views.session_update, name='update'),
]
