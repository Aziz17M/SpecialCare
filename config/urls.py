from django.contrib import admin
from django.urls import path, include
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
import graphene_django.views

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
    path('graphql/', csrf_exempt(graphene_django.views.GraphQLView.as_view(graphiql=True))),
]
