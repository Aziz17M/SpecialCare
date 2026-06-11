from django.urls import path
from . import views

app_name = 'children'

urlpatterns = [
    path('', views.child_list, name='list'),
    path('new/', views.child_create, name='create'),
    path('import/', views.child_bulk_import, name='bulk_import'),
    path('import/errors/', views.child_bulk_import_errors_csv, name='import_errors_csv'),
    path('<uuid:pk>/', views.child_detail, name='detail'),
    path('<uuid:pk>/edit/', views.child_update, name='update'),
]
