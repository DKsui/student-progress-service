from django.urls import path
from school import views

urlpatterns = [
    path('api/bootstrap', views.bootstrap),
    path('api/login', views.sign_in),
    path('api/register', views.register),
    path('api/logout', views.sign_out),
    path('api/classes', views.create_class),
    path('api/join', views.join_class),
    path('api/assign', views.assign_work),
    path('api/work/<str:assignment_id>/start', views.start_work),
    path('api/attempt/<str:attempt_id>/save', views.save_work),
    path('api/attempt/<str:attempt_id>/submit', views.submit_work),
]
