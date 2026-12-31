from django.urls import path, re_path
from config.web import serve_spa
from school import views, content, uploads

urlpatterns = [
    path('api/bootstrap', views.bootstrap),
    path('api/login', views.sign_in),
    path('api/register', views.register),
    path('api/logout', views.sign_out),
    path('api/classes', views.create_class),
    path('api/classes/<str:class_id>/invite/rotate', views.rotate_invite),
    path('api/auth/password-reset', views.password_reset),
    path('api/auth/password-reset/confirm', views.password_reset_confirm),
    path('api/tests', content.create_test),
    path('api/tests/<str:test_id>/edit', content.edit_test),
    path('api/tests/<str:test_id>/delete', content.delete_test),
    path('api/tests/<str:test_id>/attachments', uploads.upload_attachment),
    path('api/attachments/<str:attachment_id>', uploads.download_attachment),
    path('api/attachments/<str:attachment_id>/delete', uploads.delete_attachment),
    path('api/join', views.join_class),
    path('api/assign', views.assign_work),
    path('api/work/<str:assignment_id>/start', views.start_work),
    path('api/attempt/<str:attempt_id>/save', views.save_work),
    path('api/attempt/<str:attempt_id>/submit', views.submit_work),
]

# Public build files only. /api and private attachments never use the SPA fallback.
urlpatterns.append(re_path(r'^(?!api(?:/|$)|media(?:/|$))(?P<path>.*)$', serve_spa))
