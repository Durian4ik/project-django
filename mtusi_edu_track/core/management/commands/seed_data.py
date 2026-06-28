from django.core.management.base import BaseCommand
from core.models import *
from decimal import Decimal
import random



class Command(BaseCommand):
    help = 'Наполнение БД тестовыми данными'

    def handle(self, *args, **options):
        self.stdout.write('Создание тестовых данных...')

        # Очистка
        Badge.objects.all().delete()
        Achievement.objects.all().delete()
        RatingLog.objects.all().delete()
        StudentTrajectory.objects.all().delete()
        StudentGoal.objects.all().delete()
        Prerequisite.objects.all().delete()
        DisciplineCompetency.objects.all().delete()
        Discipline.objects.all().delete()
        Competency.objects.all().delete()
        User.objects.all().delete()
        Group.objects.all().delete()
        RatingSettings.objects.all().delete()

        # Группы
        groups = [
            Group.objects.create(group_name='ПО-41', faculty='ИТ', enrollment_year=2021),
            Group.objects.create(group_name='ПО-42', faculty='ИТ', enrollment_year=2021),
            Group.objects.create(group_name='ИБ-31', faculty='ИБ', enrollment_year=2022),
        ]

        # Пользователи
        teacher = User.objects.create(
            full_name='Иванов Петр Сергеевич',
            email='teacher@mtusi.ru',
            password_hash='hash123',
            role='teacher'
        )

        admin = User.objects.create(
            full_name='Сидорова Анна Владимировна',
            email='admin@mtusi.ru',
            password_hash='hash123',
            role='admin'
        )

        student_names = [
            'Козлов Артем Дмитриевич', 'Морозова Екатерина Андреевна',
            'Соколов Михаил Алексеевич', 'Попова Дарья Сергеевна',
            'Лебедев Никита Романович', 'Новикова Полина Игоревна',
            'Федоров Илья Александрович', 'Волкова Анастасия Павловна',
        ]

        students = []
        for i, name in enumerate(student_names):
            student = User.objects.create(
                full_name=name,
                email=f'student{i + 1}@mtusi.ru',
                password_hash='hash123',
                role='student',
                group=random.choice(groups)
            )
            students.append(student)

        # Компетенции
        competencies = [
            Competency.objects.create(code='ОПК-1', name='Алгоритмы и структуры данных', category='Hard Skills'),
            Competency.objects.create(code='ОПК-2', name='Базы данных и SQL', category='Hard Skills'),
            Competency.objects.create(code='ОПК-3', name='Веб-разработка', category='Hard Skills'),
            Competency.objects.create(code='ОПК-4', name='Машинное обучение', category='Hard Skills'),
            Competency.objects.create(code='ОПК-5', name='Python программирование', category='Hard Skills'),
            Competency.objects.create(code='УК-1', name='Командная работа', category='Soft Skills'),
            Competency.objects.create(code='УК-2', name='Коммуникация', category='Soft Skills'),
            Competency.objects.create(code='УК-3', name='Критическое мышление', category='Soft Skills'),
        ]

        # Дисциплины
        disciplines_data = [
            ('Высшая математика', 'Основы математического анализа', 5, 'mandatory', 1),
            ('Основы программирования', 'Введение в программирование на Python', 4, 'mandatory', 1),
            ('Алгоритмы и структуры данных', 'Изучение основных алгоритмов', 5, 'mandatory', 2),
            ('Базы данных', 'Реляционные БД и SQL', 4, 'mandatory', 2),
            ('Веб-разработка на Django', 'Создание веб-приложений', 4, 'elective', 3),
            ('Машинное обучение', 'Введение в ML', 5, 'elective', 4),
            ('Data Science', 'Анализ данных и визуализация', 4, 'elective', 4),
            ('Кибербезопасность', 'Основы информационной безопасности', 3, 'elective', 3),
            ('Мобильная разработка', 'Разработка под iOS/Android', 4, 'elective', 5),
            ('DevOps практики', 'CI/CD и контейнеризация', 3, 'elective', 5),
        ]

        disciplines = []
        for title, desc, credits, dtype, sem in disciplines_data:
            disc = Discipline.objects.create(
                title=title,
                description=desc,
                credits=credits,
                type=dtype,
                semester=sem
            )
            disciplines.append(disc)

        # Связи дисциплин с компетенциями
        links = [
            (0, 0, 0.8), (0, 4, 0.3),  # Высшая математика
            (1, 4, 0.9), (1, 0, 0.5),  # Основы программирования
            (2, 0, 0.9), (2, 4, 0.6), (2, 7, 0.4),  # Алгоритмы
            (3, 1, 0.9),  # Базы данных
            (4, 2, 0.8), (4, 4, 0.5),  # Веб на Django
            (5, 3, 0.9), (5, 4, 0.6),  # ML
            (6, 3, 0.7), (6, 4, 0.5),  # Data Science
            (7, 0, 0.3), (7, 7, 0.5),  # Кибербезопасность
            (8, 2, 0.4), (8, 4, 0.4),  # Мобильная
            (9, 5, 0.5), (9, 6, 0.6),  # DevOps
        ]

        for disc_idx, comp_idx, weight in links:
            DisciplineCompetency.objects.create(
                discipline=disciplines[disc_idx],
                competency=competencies[comp_idx],
                weight=Decimal(str(weight))
            )

        # Пререквизиты
        Prerequisite.objects.create(
            discipline=disciplines[2],  # Алгоритмы
            required_discipline=disciplines[1]  # Основы программирования
        )
        Prerequisite.objects.create(
            discipline=disciplines[4],  # Веб на Django
            required_discipline=disciplines[1]  # Основы программирования
        )
        Prerequisite.objects.create(
            discipline=disciplines[5],  # ML
            required_discipline=disciplines[0]  # Высшая математика
        )
        Prerequisite.objects.create(
            discipline=disciplines[5],  # ML
            required_discipline=disciplines[1]  # Основы программирования
        )

        # Цели студентов
        goals_texts = [
            'Хочу стать backend-разработчиком на Python',
            'Интересуюсь data science и ML',
            'Цель — красный диплом',
            'Хочу разрабатывать мобильные приложения',
            'Интересна кибербезопасность',
        ]

        for student in students:
            for goal_text in random.sample(goals_texts, 2):
                StudentGoal.objects.create(
                    user=student,
                    goal_text=goal_text
                )

        # Траектории студентов
        for student in students:
            # Обязательные дисциплины
            for disc in disciplines:
                if disc.type == 'mandatory':
                    status = random.choice(['planned', 'in_progress', 'completed'])
                    grade = random.randint(60, 100) if status == 'completed' else None
                    StudentTrajectory.objects.create(
                        user=student,
                        discipline=disc,
                        semester=disc.semester,
                        status=status,
                        grade=grade,
                        added_manually=False
                    )

            # Элективы (несколько случайных)
            electives = [d for d in disciplines if d.type == 'elective']
            for disc in random.sample(electives, min(3, len(electives))):
                StudentTrajectory.objects.create(
                    user=student,
                    discipline=disc,
                    semester=disc.semester,
                    status='planned',
                    added_manually=True
                )

        # Достижения
        achievement_data = [
            ('Олимпиада по математике', '3 место на городской олимпиаде', 15),
            ('Хакатон "Цифровой прорыв"', 'Участие в хакатоне', 10),
            ('Конференция по IT', 'Доклад на конференции', 20),
            ('Волонтерство', 'Организация мероприятия', 5),
        ]

        for student in students[:4]:
            for title, desc, points in random.sample(achievement_data, 2):
                Achievement.objects.create(
                    user=student,
                    title=title,
                    description=desc,
                    points=points,
                    status=random.choice(['pending', 'approved'])
                )

        # Бейджи
        for student in students[:5]:
            Badge.objects.create(
                user=student,
                badge_name='Python Master',
                badge_icon='python',
                source_type='course',
                source_id=1
            )
            Badge.objects.create(
                user=student,
                badge_name='SQL Expert',
                badge_icon='database',
                source_type='course',
                source_id=2
            )

        # Логи рейтинга
        for student in students:
            for i in range(10):
                score = Decimal(str(random.uniform(40, 95)))
                RatingLog.objects.create(
                    user=student,
                    total_score=score,
                    academic_component=score * Decimal('0.6'),
                    activity_component=score * Decimal('0.2'),
                    speed_component=score * Decimal('0.2'),
                    position=random.randint(1, len(students))
                )

        # Настройки рейтинга
        RatingSettings.objects.create(
            academic_weight=Decimal('0.60'),
            activity_weight=Decimal('0.20'),
            speed_weight=Decimal('0.20'),
            updated_by=teacher
        )

        self.stdout.write(self.style.SUCCESS('Тестовые данные успешно созданы!'))