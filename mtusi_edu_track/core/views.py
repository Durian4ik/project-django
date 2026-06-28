from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncDate
from .models import (
    User, Group, Discipline, Competency, DisciplineCompetency,
    Prerequisite, StudentGoal, StudentTrajectory, Achievement,
    Badge, RatingLog, RatingSettings
)
from django.http import JsonResponse
from datetime import datetime, timedelta
import json


def get_current_user(request):
    """Получение текущего пользователя из сессии"""
    user_id = request.session.get('user_id')
    if user_id:
        return User.objects.filter(user_id=user_id).first()
    return None


def dashboard(request):
    """Главный дашборд"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    if user.role == 'student':
        return student_dashboard(request)
    elif user.role in ['teacher', 'admin']:
        return teacher_dashboard(request)

    return redirect('login')


def student_dashboard(request):
    """Дашборд студента"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    # Текущий рейтинг
    current_rating = RatingLog.objects.filter(user=user).order_by('-calculated_at').first()

    # История рейтинга — последние 30 записей по возрастанию даты
    rating_history = RatingLog.objects.filter(
        user=user
    ).order_by('-calculated_at')[:30]  # Берём последние 30
    rating_history = sorted(rating_history, key=lambda x: x.calculated_at)  # Сортируем по возрастанию для графика

    # Траектории
    trajectories = StudentTrajectory.objects.filter(user=user).select_related('discipline')

    completed_count = trajectories.filter(status='completed').count()
    total_count = trajectories.count()
    progress_percent = int((completed_count / total_count * 100) if total_count > 0 else 0)

    # Бейджи
    badges = Badge.objects.filter(user=user).order_by('-awarded_at')
    badges_count = badges.count()
    latest_badges = badges[:6]

    # Компетенции для радара
    competencies_data = []
    for comp in Competency.objects.all():
        current_level = 0
        max_possible = 0

        completed = trajectories.filter(status='completed')

        all_links = DisciplineCompetency.objects.filter(
            competency=comp,
            discipline__in=trajectories.values_list('discipline_id', flat=True)
        )

        for link in all_links:
            weight = float(link.weight)
            max_possible += weight * 100

            comp_traj = completed.filter(discipline=link.discipline).first()
            if comp_traj and comp_traj.grade:
                current_level += weight * comp_traj.grade

        # Показываем процент от максимально возможного
        display_level = int((current_level / max_possible * 100) if max_possible > 0 else 0)

        competencies_data.append({
            'name': comp.name,
            'level': display_level,
            'code': comp.code,
            'id': comp.competency_id
        })

    # Настройки рейтинга
    rating_settings = RatingSettings.objects.first()

    context = {
        'user': user,
        'current_rating': current_rating,
        'rating_history': rating_history,
        'trajectories': trajectories,
        'completed_completed_count': completed_count,
        'total_disciplines': total_count,
        'progress_percent': progress_percent,
        'badges': badges,
        'badges_count': badges_count,
        'latest_badges': latest_badges,
        'competencies': competencies_data,
        'total_count': total_count,
        'completed_count': completed_count,
        'rating_settings': rating_settings,
    }

    return render(request, 'dashboard/student_dashboard.html', context)


def teacher_dashboard(request):
    """Дашборд преподавателя"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    total_students = User.objects.filter(role='student').count()

    # Средний рейтинг
    latest_ratings = RatingLog.objects.filter(
        calculated_at__date=datetime.now().date()
    ).aggregate(avg=Avg('total_score'))
    avg_rating = latest_ratings['avg'] or 0

    # Студенты в зоне риска — последний рейтинг < 30
    all_students = User.objects.filter(role='student')
    at_risk_students = []

    for student in all_students:
        last_rating = RatingLog.objects.filter(user=student).order_by('-calculated_at').first()
        if last_rating and last_rating.total_score < 30:
            student.current_rating = float(last_rating.total_score)
            student.rating_position = last_rating.position
            student.completed_count = StudentTrajectory.objects.filter(
                user=student, status='completed'
            ).count()
            student.total_count = StudentTrajectory.objects.filter(user=student).count()
            at_risk_students.append(student)

    at_risk_count = len(at_risk_students)

    # Достижения на проверке
    pending_achievements = Achievement.objects.filter(status='pending')
    pending_count = pending_achievements.count()

    # Тепловая карта компетенций
    competencies_heatmap = []
    students = User.objects.filter(role='student')
    for comp in Competency.objects.all():
        total_level = 0
        student_count = 0
        for student in students:
            trajectories = StudentTrajectory.objects.filter(user=student)
            current = 0
            max_possible = 0
            links = DisciplineCompetency.objects.filter(
                competency=comp,
                discipline__in=trajectories.values_list('discipline_id', flat=True)
            )
            for link in links:
                weight = float(link.weight)
                max_possible += weight * 100
                traj = trajectories.filter(discipline=link.discipline, status='completed').first()
                if traj and traj.grade:
                    current += weight * traj.grade
            if max_possible > 0:
                level = int((current / max_possible) * 100)
                total_level += level
                student_count += 1
        avg_level = int(total_level / student_count) if student_count > 0 else 0
        competencies_heatmap.append({
            'name': comp.name,
            'avg_level': avg_level,
            'code': comp.code
        })

    context = {
        'user': user,
        'total_students': total_students,
        'avg_rating': avg_rating,
        'at_risk_students': at_risk_students,
        'at_risk_count': at_risk_count,
        'pending_achievements': pending_count,
        'pending_achievements_list': pending_achievements[:10],
        'competencies_heatmap': competencies_heatmap,
    }

    return render(request, 'dashboard/teacher_dashboard.html', context)


def my_trajectory(request):
    """Моя траектория"""
    user = get_current_user(request)

    trajectories = StudentTrajectory.objects.filter(
        user=user
    ).select_related('discipline').order_by('semester')

    # Группировка по семестрам
    semesters_dict = {}
    for t in trajectories:
        sem = t.semester
        if sem not in semesters_dict:
            semesters_dict[sem] = []
        semesters_dict[sem].append(t)

    semesters = [
        {'semester': sem, 'disciplines': discs}
        for sem, discs in sorted(semesters_dict.items())
    ]

    completed_count = trajectories.filter(status='completed').count()
    total_count = trajectories.count()
    progress_percent = int((completed_count / total_count * 100) if total_count > 0 else 0)

    context = {
        'user': user,
        'semesters': semesters,
        'completed_count': completed_count,
        'total_count': total_count,
        'progress_percent': progress_percent,
    }

    return render(request, 'trajectory/my_trajectory.html', context)


def constructor(request):
    """Конструктор траектории"""
    user = get_current_user(request)

    # Доступные элективы (еще не добавленные)
    added_disciplines = StudentTrajectory.objects.filter(
        user=user
    ).values_list('discipline_id', flat=True)

    available_electives = Discipline.objects.filter(
        type='elective'
    ).exclude(
        discipline_id__in=added_disciplines
    ).prefetch_related('prerequisites__required_discipline')

    # Сводка по семестрам
    semesters_summary = []
    for sem in range(1, 9):
        current = StudentTrajectory.objects.filter(
            user=user, semester=sem
        ).aggregate(total=Sum('discipline__credits'))['total'] or 0
        semesters_summary.append({
            'number': sem,
            'current_credits': current,
            'max_credits': 30,
            'load_percent': min(int(current / 30 * 100), 100)
        })

    # AI рекомендации (упрощенно)
    goals = StudentGoal.objects.filter(user=user)
    ai_recommendations = []
    if goals.exists():
        for elective in available_electives[:3]:
            ai_recommendations.append({
                'discipline': elective,
                'reason': 'Рекомендуется для достижения ваших целей'
            })

    context = {
        'user': user,
        'available_electives': available_electives,
        'semesters_summary': semesters_summary,
        'ai_recommendations': ai_recommendations,
    }

    return render(request, 'trajectory/constructor.html', context)


def my_rating(request):
    """Мой рейтинг"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    current_rating = RatingLog.objects.filter(user=user).order_by('-calculated_at').first()

    # История для графика — последние 30 по возрастанию
    rating_history_chart = RatingLog.objects.filter(
        user=user
    ).order_by('-calculated_at')[:30]
    rating_history_chart = sorted(rating_history_chart, key=lambda x: x.calculated_at)

    # История для таблицы (последние 20, по убыванию)
    rating_history_table = RatingLog.objects.filter(
        user=user
    ).order_by('-calculated_at')[:20]

    settings = RatingSettings.objects.first()

    context = {
        'user': user,
        'current_rating': current_rating,
        'rating_history_chart': rating_history_chart,
        'rating_history_table': rating_history_table,
        'rating_settings': settings,
    }

    return render(request, 'rating/my_rating.html', context)


def rating_management(request):
    """Управление рейтингом (для преподавателей)"""
    user = get_current_user(request)
    settings = RatingSettings.objects.first()

    # Топ-10 студентов
    top_students = User.objects.filter(role='student')[:10]
    for student in top_students:
        rating = RatingLog.objects.filter(user=student).order_by('-calculated_at').first()
        student.current_score = rating.total_score if rating else 0

    context = {
        'user': user,
        'settings': settings,
        'top_students': top_students,
    }

    return render(request, 'rating/rating_management.html', context)


def my_badges(request):
    """Мои бейджи"""
    user = get_current_user(request)
    badges = Badge.objects.filter(user=user).order_by('-awarded_at')

    context = {
        'user': user,
        'badges': badges,
    }

    return render(request, 'badges/my_badges.html', context)


def profile(request):
    """Профиль пользователя с редактированием"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    if request.method == 'POST':
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            action = request.POST.get('action')

            if action == 'add_goal':
                goal_text = request.POST.get('goal_text', '').strip()
                if goal_text:
                    StudentGoal.objects.create(user=user, goal_text=goal_text)
                    return JsonResponse({
                        'success': True,
                        'message': 'Цель добавлена',
                        'goal_id': StudentGoal.objects.filter(user=user).latest('created_at').goal_id,
                        'goal_text': goal_text
                    })
                return JsonResponse({'success': False, 'error': 'Пустая цель'})

            elif action == 'delete_goal':
                goal_id = request.POST.get('goal_id')
                StudentGoal.objects.filter(goal_id=goal_id, user=user).delete()
                return JsonResponse({'success': True, 'message': 'Цель удалена'})

    goals = StudentGoal.objects.filter(user=user)

    # === СТАТИСТИКА ===
    trajectories_count = StudentTrajectory.objects.filter(user=user).count()
    completed_count = StudentTrajectory.objects.filter(user=user, status='completed').count()
    badges_count = Badge.objects.filter(user=user).count()

    context = {
        'user': user,
        'goals': goals,
        'trajectories_count': trajectories_count,
        'completed_count': completed_count,
        'badges_count': badges_count,
    }

    return render(request, 'profile/my_profile.html', context)


def content_management(request):
    """Управление контентом (для преподавателей)"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    disciplines = Discipline.objects.all().order_by('semester', 'title')
    competencies = Competency.objects.all().order_by('code')

    context = {
        'user': user,
        'disciplines': disciplines,
        'competencies': competencies,
    }

    return render(request, 'dashboard/content_management.html', context)


def login_view(request):
    """Страница входа"""
    # Если уже вошёл — редирект на дашборд
    if get_current_user(request):
        return redirect('dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()

        user = User.objects.filter(email=email, password_hash=password).first()

        if user:
            # Сохраняем user_id в сессии
            request.session['user_id'] = user.user_id
            messages.success(request, f'Добро пожаловать, {user.full_name}!')
            return redirect('dashboard')
        else:
            messages.error(request, 'Неверный email или пароль')

    return render(request, 'auth/login.html')


def logout_view(request):
    """Выход из системы"""
    request.session.flush()
    messages.info(request, 'Вы вышли из системы')
    return redirect('login')


def competency_details(request):
    """Детальная карта компетенций студента"""
    user = get_current_user(request)
    if not user:
        return redirect('login')

    competencies_data = []
    trajectories = StudentTrajectory.objects.filter(user=user)

    for comp in Competency.objects.all():
        current_level = 0
        max_possible = 0

        completed = trajectories.filter(status='completed')

        all_links = DisciplineCompetency.objects.filter(
            competency=comp,
            discipline__in=trajectories.values_list('discipline_id', flat=True)
        )

        for link in all_links:
            weight = float(link.weight)
            max_possible += weight * 100

            comp_traj = completed.filter(discipline=link.discipline).first()
            if comp_traj and comp_traj.grade:
                current_level += weight * comp_traj.grade

        # Точно такой же расчёт как на главной
        if max_possible > 0:
            display_level = int((current_level / max_possible) * 100)
        else:
            display_level = 0

        # Ограничение 100
        display_level = min(display_level, 100)

        related_disciplines = Discipline.objects.filter(
            disciplinecompetency__competency=comp
        ).distinct()

        competencies_data.append({
            'code': comp.code,
            'name': comp.name,
            'category': comp.category,
            'level': display_level,
            'disciplines': related_disciplines
        })

    context = {
        'user': user,
        'competencies': competencies_data,
    }

    return render(request, 'dashboard/competency_details.html', context)


def submit_achievement(request):
    """Страница подачи достижения студентом"""
    user = get_current_user(request)
    if not user or user.role != 'student':
        return redirect('login')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        points = request.POST.get('points', '5')
        file = request.FILES.get('file')

        if title and description:
            achievement = Achievement.objects.create(
                user=user,
                title=title,
                description=description,
                points=int(points),
                status='pending'
            )

            if file:
                # Сохраняем файл
                achievement.file_path = file.name
                achievement.save()
                # Сохраняем сам файл в media/achievements/
                with open(f'media/achievements/{file.name}', 'wb+') as dest:
                    for chunk in file.chunks():
                        dest.write(chunk)

            messages.success(request, 'Достижение отправлено на проверку!')
            return redirect('dashboard')

    return render(request, 'achievements/submit.html', {'user': user})


def achievement_detail(request, achievement_id):
    """Детальный просмотр достижения (для преподавателя)"""
    user = get_current_user(request)
    if not user or user.role not in ['teacher', 'admin']:
        return redirect('login')

    achievement = get_object_or_404(Achievement, pk=achievement_id)

    return render(request, 'achievements/detail.html', {
        'user': user,
        'achievement': achievement
    })


def grades_journal(request):
    """Журнал оценок — список групп и студентов"""
    user = get_current_user(request)
    if not user or user.role not in ['teacher', 'admin']:
        return redirect('login')

    groups = Group.objects.all().order_by('group_name')
    selected_group_id = request.GET.get('group_id')

    if selected_group_id:
        selected_group = get_object_or_404(Group, pk=selected_group_id)
    else:
        selected_group = groups.first()

    students = User.objects.filter(
        role='student', group=selected_group
    ).order_by('full_name') if selected_group else []

    # Для каждого студента считаем статистику
    for student in students:
        total = StudentTrajectory.objects.filter(user=student).count()
        completed = StudentTrajectory.objects.filter(user=student, status='completed').count()
        student.total_disciplines = total
        student.completed_disciplines = completed

    context = {
        'user': user,
        'groups': groups,
        'selected_group': selected_group,
        'students': students,
    }

    return render(request, 'teacher/grades_journal.html', context)


def student_grades(request, student_id):
    """Оценки конкретного студента"""
    user = get_current_user(request)
    if not user or user.role not in ['teacher', 'admin']:
        return redirect('login')

    student = get_object_or_404(User, pk=student_id, role='student')

    # Только дисциплины из траектории студента
    trajectories = StudentTrajectory.objects.filter(
        user=student
    ).select_related('discipline').order_by('semester', 'discipline__title')

    context = {
        'user': user,
        'student': student,
        'trajectories': trajectories,
    }

    return render(request, 'teacher/student_grades.html', context)


def admin_users(request):
    """Управление пользователями (только для админа)"""
    user = get_current_user(request)
    if not user or user.role != 'admin':
        return redirect('login')

    users = User.objects.all().select_related('group').order_by('role', 'full_name')
    groups = Group.objects.all()

    context = {
        'user': user,
        'users': users,
        'groups': groups,
    }

    return render(request, 'admin/users.html', context)