from datetime import datetime

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import get_object_or_404
from django.db.models import Sum
from .models import (
    StudentTrajectory, Discipline, Achievement, Badge,
    RatingLog, RatingSettings, User, StudentGoal, DisciplineCompetency, Competency, Group
)
from decimal import Decimal
import json


@require_http_methods(["POST"])
@csrf_exempt
def add_to_trajectory(request):
    """Добавление дисциплины в траекторию"""
    try:
        data = json.loads(request.body)
        discipline_id = data.get('discipline_id')
        semester = data.get('semester')

        # Берём пользователя из сессии
        user_id = request.session.get('user_id')
        if not user_id:
            return JsonResponse({'success': False, 'error': 'Не авторизован'})
        user = User.objects.filter(user_id=user_id).first()
        if not user:
            return JsonResponse({'success': False, 'error': 'Пользователь не найден'})

        discipline = get_object_or_404(Discipline, pk=discipline_id)

        # Проверяем, не добавлена ли уже
        if StudentTrajectory.objects.filter(user=user, discipline=discipline).exists():
            return JsonResponse({'success': False, 'error': 'Дисциплина уже в траектории'})

        # Проверяем пререквизиты
        prereqs = discipline.prerequisites.all()
        for prereq in prereqs:
            if not StudentTrajectory.objects.filter(
                    user=user,
                    discipline=prereq.required_discipline,
                    status='completed'
            ).exists():
                return JsonResponse({
                    'success': False,
                    'error': f'Требуется пройти: {prereq.required_discipline.title}'
                })

        # Добавляем
        trajectory = StudentTrajectory.objects.create(
            user=user,
            discipline=discipline,
            semester=semester,
            status='planned',
            added_manually=True
        )

        # Пересчитываем сводку
        semesters_summary = []
        for sem in range(1, 9):
            total = StudentTrajectory.objects.filter(
                user=user, semester=sem
            ).aggregate(s=Sum('discipline__credits'))['s'] or 0
            semesters_summary.append({
                'number': sem,
                'current_credits': total,
                'max_credits': 30,
                'load_percent': min(int(total / 30 * 100), 100)
            })

        return JsonResponse({
            'success': True,
            'trajectory_id': trajectory.trajectory_id,
            'summary': semesters_summary
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["DELETE"])
@csrf_exempt
def remove_from_trajectory(request, trajectory_id):
    """Удаление дисциплины из траектории"""
    try:
        trajectory = get_object_or_404(StudentTrajectory, pk=trajectory_id)

        if not trajectory.added_manually:
            return JsonResponse({'success': False, 'error': 'Нельзя удалить обязательную дисциплину'})

        user = trajectory.user
        trajectory.delete()

        # Пересчитываем сводку
        semesters_summary = []
        for sem in range(1, 9):
            total = StudentTrajectory.objects.filter(
                user=user, semester=sem
            ).aggregate(s=Sum('discipline__credits'))['s'] or 0
            semesters_summary.append({
                'number': sem,
                'current_credits': total,
                'max_credits': 30,
                'load_percent': min(int(total / 30 * 100), 100)
            })

        return JsonResponse({
            'success': True,
            'summary': semesters_summary
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def update_rating_settings(request):
    """Обновление настроек рейтинга и пересчёт рейтингов всех студентов"""
    try:
        data = json.loads(request.body)

        settings = RatingSettings.objects.first()
        if not settings:
            settings = RatingSettings()

        old_academic = settings.academic_weight
        old_activity = settings.activity_weight
        old_speed = settings.speed_weight

        new_academic = Decimal(str(data['academic_weight']))
        new_activity = Decimal(str(data['activity_weight']))
        new_speed = Decimal(str(data['speed_weight']))

        # Сохраняем новые веса
        settings.academic_weight = new_academic
        settings.activity_weight = new_activity
        settings.speed_weight = new_speed
        settings.save()

        # === ПЕРЕСЧЁТ РЕЙТИНГА ВСЕХ СТУДЕНТОВ ===
        preview = []
        students = User.objects.filter(role='student')

        for student in students:
            # 1. GPA
            grades = list(StudentTrajectory.objects.filter(
                user=student,
                status='completed',
                grade__isnull=False
            ).values_list('grade', flat=True))
            gpa = sum(grades) / len(grades) if grades else 0

            # 2. Активность
            activity_points = Achievement.objects.filter(
                user=student,
                status='approved'
            ).aggregate(total=Sum('points'))['total'] or 0
            activity_score = min(float(activity_points), 100)

            # 3. Скорость
            total_traj = StudentTrajectory.objects.filter(user=student).count()
            completed_traj = StudentTrajectory.objects.filter(
                user=student,
                status='completed'
            ).count()
            speed_score = (completed_traj / total_traj * 100) if total_traj > 0 else 0

            # Старый рейтинг
            old_total = float(gpa) * float(old_academic) + \
                        activity_score * float(old_activity) + \
                        speed_score * float(old_speed)

            # Новый рейтинг
            new_total = float(gpa) * float(new_academic) + \
                        activity_score * float(new_activity) + \
                        speed_score * float(new_speed)

            # === СОХРАНЯЕМ НОВЫЙ РЕЙТИНГ В БД ===
            RatingLog.objects.create(
                user=student,
                total_score=new_total,
                academic_component=float(gpa) * float(new_academic),
                activity_component=activity_score * float(new_activity),
                speed_component=speed_score * float(new_speed),
                position=None  # Позиции пересчитаем ниже
            )

            delta = new_total - old_total
            preview.append({
                'user_id': student.user_id,
                'full_name': student.full_name,
                'old_score': round(old_total, 1),
                'new_score': round(new_total, 1),
                'delta': round(delta, 1)
            })

        # === ПЕРЕСЧИТЫВАЕМ ПОЗИЦИИ ===
        # Получаем последний рейтинг каждого студента
        students_for_positions = User.objects.filter(role='student')
        latest_ratings = []

        for student in students_for_positions:
            last_rating = RatingLog.objects.filter(user=student).order_by('-calculated_at').first()
            if last_rating:
                latest_ratings.append(last_rating)

        # Сортируем по убыванию балла
        sorted_ratings = sorted(latest_ratings, key=lambda r: r.total_score, reverse=True)

        # Присваиваем позиции
        for position, rating in enumerate(sorted_ratings, 1):
            rating.position = position
            rating.save(update_fields=['position'])

        # Сортируем превью по новому рейтингу
        preview.sort(key=lambda x: x['new_score'], reverse=True)

        return JsonResponse({
            'success': True,
            'preview': preview,
            'message': f'Рейтинги {len(students)} студентов пересчитаны и сохранены'
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def approve_achievement(request, achievement_id):
    """Подтверждение достижения с пересчётом рейтинга студента"""
    try:
        achievement = get_object_or_404(Achievement, pk=achievement_id)
        achievement.status = 'approved'
        achievement.verified_by = User.objects.filter(role='teacher').first()
        achievement.save()

        # Выдаём бейдж
        Badge.objects.create(
            user=achievement.user,
            badge_name=f'За достижение: {achievement.title[:30]}',
            badge_icon='trophy',
            source_type='achievement',
            source_id=achievement.achievement_id
        )

        # === ПЕРЕСЧЁТ РЕЙТИНГА СТУДЕНТА ===
        student = achievement.user
        settings = RatingSettings.objects.first()

        if settings:
            # GPA
            grades = list(StudentTrajectory.objects.filter(
                user=student, status='completed', grade__isnull=False
            ).values_list('grade', flat=True))
            gpa = sum(grades) / len(grades) if grades else 0

            # Активность (теперь с новым достижением!)
            activity_points = Achievement.objects.filter(
                user=student, status='approved'
            ).aggregate(total=Sum('points'))['total'] or 0
            activity_score = min(float(activity_points), 100)

            # Скорость
            total_traj = StudentTrajectory.objects.filter(user=student).count()
            completed_traj = StudentTrajectory.objects.filter(
                user=student, status='completed'
            ).count()
            speed_score = (completed_traj / total_traj * 100) if total_traj > 0 else 0

            # Итоговый рейтинг
            new_total = float(gpa) * float(settings.academic_weight) + \
                        activity_score * float(settings.activity_weight) + \
                        speed_score * float(settings.speed_weight)

            # Сохраняем в историю
            RatingLog.objects.create(
                user=student,
                total_score=new_total,
                academic_component=float(gpa) * float(settings.academic_weight),
                activity_component=activity_score * float(settings.activity_weight),
                speed_component=speed_score * float(settings.speed_weight)
            )

            # Пересчитываем позиции всех студентов
            students = User.objects.filter(role='student')
            latest_ratings = []
            for s in students:
                last = RatingLog.objects.filter(user=s).order_by('-calculated_at').first()
                if last:
                    latest_ratings.append(last)

            sorted_ratings = sorted(latest_ratings, key=lambda r: r.total_score, reverse=True)
            for position, rating in enumerate(sorted_ratings, 1):
                rating.position = position
                rating.save(update_fields=['position'])

        return JsonResponse({'success': True})

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def reject_achievement(request, achievement_id):
    """Отклонение достижения"""
    try:
        achievement = get_object_or_404(Achievement, pk=achievement_id)
        achievement.status = 'rejected'
        achievement.verified_by = User.objects.filter(role='teacher').first()
        achievement.save()

        return JsonResponse({'success': True})

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def add_goal(request):
    """Добавление цели"""
    try:
        user_id = request.session.get('user_id')
        if not user_id:
            return JsonResponse({'success': False, 'error': 'Не авторизован'})

        user = User.objects.filter(user_id=user_id).first()
        goal_text = request.POST.get('goal_text', '').strip()

        if not goal_text:
            return JsonResponse({'success': False, 'error': 'Пустая цель'})

        goal = StudentGoal.objects.create(user=user, goal_text=goal_text)

        return JsonResponse({
            'success': True,
            'goal_id': goal.goal_id,
            'goal_text': goal_text
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["DELETE"])
@csrf_exempt
def delete_goal(request, goal_id):
    """Удаление цели"""
    try:
        user_id = request.session.get('user_id')
        StudentGoal.objects.filter(goal_id=goal_id, user_id=user_id).delete()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def update_profile(request):
    """Обновление аватарки"""
    try:
        user_id = request.session.get('user_id')
        if not user_id:
            return JsonResponse({'success': False, 'error': 'Не авторизован'})

        user = User.objects.filter(user_id=user_id).first()
        if not user:
            return JsonResponse({'success': False, 'error': 'Пользователь не найден'})

        if 'avatar' in request.FILES:
            # Удаляем старый аватар
            if user.avatar:
                user.avatar.delete(save=False)
            # Сохраняем новый
            user.avatar = request.FILES['avatar']
            user.save()

            return JsonResponse({
                'success': True,
                'message': 'Аватар обновлён',
                'avatar_url': user.avatar.url if user.avatar else None
            })
        else:
            return JsonResponse({'success': False, 'error': 'Файл не найден'})

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def add_discipline(request):
    """Добавление новой дисциплины"""
    try:
        data = json.loads(request.body)

        discipline = Discipline.objects.create(
            title=data['title'],
            description=data['description'],
            credits=data['credits'],
            type=data['type'],
            semester=data['semester']
        )

        return JsonResponse({
            'success': True,
            'discipline_id': discipline.discipline_id
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def update_discipline(request, discipline_id):
    """Обновление дисциплины"""
    try:
        data = json.loads(request.body)
        discipline = get_object_or_404(Discipline, pk=discipline_id)

        discipline.title = data['title']
        discipline.description = data['description']
        discipline.credits = data['credits']
        discipline.type = data['type']
        discipline.semester = data['semester']
        discipline.save()

        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["GET"])
def get_discipline_competencies(request, discipline_id):
    """Получить компетенции, связанные с дисциплиной"""
    try:
        links = DisciplineCompetency.objects.filter(discipline_id=discipline_id)
        competencies = []
        for link in links:
            competencies.append({
                'competency_id': link.competency.competency_id,
                'weight': float(link.weight)
            })
        return JsonResponse({'competencies': competencies})
    except Exception as e:
        return JsonResponse({'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def add_discipline(request):
    """Добавление новой дисциплины с компетенциями"""
    try:
        data = json.loads(request.body)

        # ОТЛАДКА — посмотрим что пришло
        print("=" * 50)
        print("ПРИШЛИ ДАННЫЕ:", data)
        print("КОМПЕТЕНЦИИ:", data.get('competencies', []))
        print("=" * 50)

        discipline = Discipline.objects.create(
            title=data['title'],
            description=data['description'],
            credits=data['credits'],
            type=data['type'],
            semester=data['semester']
        )

        # Добавляем связи с компетенциями
        for comp_data in data.get('competencies', []):
            print(f"  Добавляю компетенцию: {comp_data}")
            competency = Competency.objects.get(competency_id=comp_data['competency_id'])
            DisciplineCompetency.objects.create(
                discipline=discipline,
                competency=competency,
                weight=Decimal(str(comp_data['weight']))
            )
            print(f"  -> Успешно: {competency.name} вес {comp_data['weight']}")

        return JsonResponse({
            'success': True,
            'discipline_id': discipline.discipline_id,
            'competencies_count': len(data.get('competencies', []))
        })
    except Exception as e:
        print(f"ОШИБКА: {e}")
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def update_discipline(request, discipline_id):
    """Обновление дисциплины с компетенциями"""
    try:
        data = json.loads(request.body)
        print("=" * 50)
        print(f"ОБНОВЛЕНИЕ ДИСЦИПЛИНЫ ID={discipline_id}")
        print("ДАННЫЕ:", data)
        print("КОМПЕТЕНЦИИ:", data.get('competencies', []))
        print("=" * 50)

        discipline = get_object_or_404(Discipline, pk=discipline_id)

        discipline.title = data['title']
        discipline.description = data['description']
        discipline.credits = data['credits']
        discipline.type = data['type']
        discipline.semester = data['semester']
        discipline.save()

        # Удаляем старые связи
        old_links = DisciplineCompetency.objects.filter(discipline=discipline)
        print(f"Удалено старых связей: {old_links.count()}")
        old_links.delete()

        # Создаём новые
        for comp_data in data.get('competencies', []):
            print(f"  Добавляю: comp_id={comp_data['competency_id']}, weight={comp_data['weight']}")
            competency = Competency.objects.get(competency_id=comp_data['competency_id'])
            link = DisciplineCompetency.objects.create(
                discipline=discipline,
                competency=competency,
                weight=Decimal(str(comp_data['weight']))
            )
            print(f"  -> Создано: {link}")

        return JsonResponse({'success': True})
    except Exception as e:
        print(f"ОШИБКА: {e}")
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def set_grade(request):
    """Выставление оценки (без пересчёта рейтинга)"""
    try:
        data = json.loads(request.body)
        trajectory_id = data.get('trajectory_id')
        grade = data.get('grade')

        traj = get_object_or_404(StudentTrajectory, pk=trajectory_id)

        if grade is not None and grade > 0:
            traj.grade = grade
            traj.status = 'completed'
        else:
            traj.grade = None
            traj.status = 'planned'

        traj.save()

        return JsonResponse({'success': True, 'grade': grade})

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def recalculate_rating(request):
    """Пересчёт рейтинга одного студента (перезапись последней записи за сегодня)"""
    try:
        data = json.loads(request.body)
        student_id = data.get('student_id')
        student = get_object_or_404(User, pk=student_id, role='student')

        settings = RatingSettings.objects.first()
        if not settings:
            return JsonResponse({'success': False, 'error': 'Настройки рейтинга не найдены'})

        # GPA
        grades_list = list(StudentTrajectory.objects.filter(
            user=student, status='completed', grade__isnull=False
        ).values_list('grade', flat=True))
        gpa = sum(grades_list) / len(grades_list) if grades_list else 0

        # Активность
        activity_points = Achievement.objects.filter(
            user=student, status='approved'
        ).aggregate(total=Sum('points'))['total'] or 0
        activity_score = min(float(activity_points), 100)

        # Скорость
        total_traj = StudentTrajectory.objects.filter(user=student).count()
        completed_traj = StudentTrajectory.objects.filter(user=student, status='completed').count()
        speed_score = (completed_traj / total_traj * 100) if total_traj > 0 else 0

        new_total = float(gpa) * float(settings.academic_weight) + \
                    activity_score * float(settings.activity_weight) + \
                    speed_score * float(settings.speed_weight)

        # Найти последнюю запись за сегодня
        today = datetime.now().date()
        last_today = RatingLog.objects.filter(
            user=student,
            calculated_at__date=today
        ).order_by('-calculated_at').first()

        if last_today:
            # Перезаписываем
            last_today.total_score = new_total
            last_today.academic_component = float(gpa) * float(settings.academic_weight)
            last_today.activity_component = activity_score * float(settings.activity_weight)
            last_today.speed_component = speed_score * float(settings.speed_weight)
            last_today.save()
        else:
            # Создаём новую
            RatingLog.objects.create(
                user=student,
                total_score=new_total,
                academic_component=float(gpa) * float(settings.academic_weight),
                activity_component=activity_score * float(settings.activity_weight),
                speed_component=speed_score * float(settings.speed_weight)
            )

        # Пересчитываем позиции
        all_students = User.objects.filter(role='student')
        latest_ratings = []
        for s in all_students:
            last = RatingLog.objects.filter(user=s).order_by('-calculated_at').first()
            if last:
                latest_ratings.append(last)

        sorted_ratings = sorted(latest_ratings, key=lambda r: r.total_score, reverse=True)
        for position, rating in enumerate(sorted_ratings, 1):
            rating.position = position
            rating.save(update_fields=['position'])

        return JsonResponse({
            'success': True,
            'new_rating': round(new_total, 2)
        })

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def admin_create_user(request):
    """Создание пользователя админом"""
    try:
        data = json.loads(request.body)

        user = User.objects.create(
            full_name=data['full_name'],
            email=data['email'],
            password_hash=data['password'],
            role=data['role'],
            group_id=data.get('group_id')
        )

        return JsonResponse({'success': True, 'user_id': user.user_id})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["DELETE"])
@csrf_exempt
def admin_delete_user(request, user_id):
    """Удаление пользователя админом"""
    try:
        user = get_object_or_404(User, pk=user_id)
        user.delete()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def admin_reset_password(request, user_id):
    """Сброс пароля пользователя админом"""
    try:
        user = get_object_or_404(User, pk=user_id)
        user.password_hash = 'hash123'  # Дефолтный пароль
        user.save()
        return JsonResponse({'success': True, 'message': 'Пароль сброшен на hash123'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@require_http_methods(["POST"])
@csrf_exempt
def admin_update_user(request, user_id):
    """Редактирование пользователя админом"""
    try:
        data = json.loads(request.body)
        user = get_object_or_404(User, pk=user_id)

        user.full_name = data['full_name']
        user.email = data['email']
        user.role = data['role']
        if data.get('group_id'):
            user.group = Group.objects.get(group_id=data['group_id'])
        else:
            user.group = None
        user.save()

        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})