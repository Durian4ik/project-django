from django.urls import path
from . import views, api

urlpatterns = [
    # Аутентификация
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Главные страницы
    path('', views.dashboard, name='dashboard'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # Траектория
    path('trajectory/', views.my_trajectory, name='my_trajectory'),
    path('constructor/', views.constructor, name='constructor'),
    path('competencies/', views.competency_details, name='competency_details'),

    # Рейтинг
    path('rating/', views.my_rating, name='my_rating'),
    path('rating/manage/', views.rating_management, name='rating_management'),

    # Бейджи
    path('badges/', views.my_badges, name='my_badges'),

    # Профиль
    path('profile/', views.profile, name='profile'),

    # Панель преподавателя
    path('teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('content/', views.content_management, name='content_management'),
    path('api/discipline/add/', api.add_discipline, name='api_add_discipline'),
    path('api/discipline/<int:discipline_id>/update/', api.update_discipline, name='api_update_discipline'),
    path('api/discipline/<int:discipline_id>/competencies/', api.get_discipline_competencies, name='api_get_discipline_competencies'),
    path('grades/', views.grades_journal, name='grades_journal'),
    path('api/grade/set/', api.set_grade, name='api_set_grade'),
    path('grades/student/<int:student_id>/', views.student_grades, name='student_grades'),

    # API для траектории
    path('api/trajectory/add/', api.add_to_trajectory, name='api_add_trajectory'),
    path('api/trajectory/<int:trajectory_id>/remove/', api.remove_from_trajectory, name='api_remove_trajectory'),

    # API для рейтинга
    path('api/rating/settings/', api.update_rating_settings, name='api_rating_settings'),
    path('api/achievement/<int:achievement_id>/approve/', api.approve_achievement, name='api_approve_achievement'),
    path('api/achievement/<int:achievement_id>/reject/', api.reject_achievement, name='api_reject_achievement'),
    path('api/rating/recalculate/', api.recalculate_rating, name='api_recalculate_rating'),

    # API для профиля  ← ЭТИ ТРИ ДОЛЖНЫ БЫТЬ!
    path('api/profile/update/', api.update_profile, name='api_update_profile'),
    path('api/profile/goals/add/', api.add_goal, name='api_add_goal'),
    path('api/profile/goals/<int:goal_id>/delete/', api.delete_goal, name='api_delete_goal'),

    path('achievements/submit/', views.submit_achievement, name='submit_achievement'),
    path('achievements/<int:achievement_id>/', views.achievement_detail, name='achievement_detail'),

    # Админ-панель
    path('admin/users/', views.admin_users, name='admin_users'),
    path('api/admin/user/create/', api.admin_create_user, name='api_admin_create_user'),
    path('api/admin/user/<int:user_id>/delete/', api.admin_delete_user, name='api_admin_delete_user'),
    path('api/admin/user/<int:user_id>/reset-password/', api.admin_reset_password, name='api_admin_reset_password'),
    path('api/admin/user/<int:user_id>/update/', api.admin_update_user, name='api_admin_update_user'),
]