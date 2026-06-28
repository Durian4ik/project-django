from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone


class Group(models.Model):
    """Учебные группы"""
    group_id = models.AutoField(primary_key=True)
    group_name = models.CharField(max_length=20, unique=True, verbose_name="Название группы")
    faculty = models.CharField(max_length=100, verbose_name="Факультет")
    enrollment_year = models.IntegerField(verbose_name="Год набора")

    class Meta:
        db_table = 'groups'
        verbose_name = 'Группа'
        verbose_name_plural = 'Группы'
        ordering = ['group_name']

    def __str__(self):
        return self.group_name


class User(models.Model):
    """Пользователи системы"""
    ROLE_CHOICES = [
        ('student', 'Студент'),
        ('teacher', 'Преподаватель'),
        ('admin', 'Администратор'),
    ]

    user_id = models.AutoField(primary_key=True)
    full_name = models.CharField(max_length=255, verbose_name="ФИО")
    email = models.EmailField(unique=True, verbose_name="Email")
    password_hash = models.CharField(max_length=255, verbose_name="Хэш пароля")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, verbose_name="Роль")
    group = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='students',
        verbose_name="Группа"
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        null=True,
        blank=True,
        verbose_name="Аватар"
    )
    created_at = models.DateTimeField(default=timezone.now, verbose_name="Дата регистрации")

    class Meta:
        db_table = 'users'
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'
        ordering = ['full_name']

    def __str__(self):
        return f"{self.full_name} ({self.get_role_display()})"

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False


class Competency(models.Model):
    """Компетенции (навыки)"""
    CATEGORY_CHOICES = [
        ('Hard Skills', 'Hard Skills'),
        ('Soft Skills', 'Soft Skills'),
    ]

    competency_id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=20, unique=True, verbose_name="Код компетенции")
    name = models.CharField(max_length=255, verbose_name="Название")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, verbose_name="Категория")

    class Meta:
        db_table = 'competencies'
        verbose_name = 'Компетенция'
        verbose_name_plural = 'Компетенции'
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.name}"


class Discipline(models.Model):
    """Дисциплины (курсы)"""
    TYPE_CHOICES = [
        ('mandatory', 'Обязательная'),
        ('elective', 'По выбору'),
    ]

    discipline_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=255, verbose_name="Название")
    description = models.TextField(verbose_name="Описание")
    credits = models.IntegerField(verbose_name="Трудоемкость (ЗЕТ)")
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, verbose_name="Тип")
    semester = models.IntegerField(verbose_name="Рекомендуемый семестр")
    competencies = models.ManyToManyField(
        Competency,
        through='DisciplineCompetency',
        related_name='disciplines'
    )

    class Meta:
        db_table = 'disciplines'
        verbose_name = 'Дисциплина'
        verbose_name_plural = 'Дисциплины'
        ordering = ['semester', 'title']

    def __str__(self):
        return self.title


class DisciplineCompetency(models.Model):
    """Связь дисциплин и компетенций"""
    disc_comp_id = models.AutoField(primary_key=True)
    discipline = models.ForeignKey(Discipline, on_delete=models.CASCADE)
    competency = models.ForeignKey(Competency, on_delete=models.CASCADE)
    weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        verbose_name="Вес"
    )

    class Meta:
        db_table = 'discipline_competencies'
        unique_together = [['discipline', 'competency']]
        verbose_name = 'Связь дисциплина-компетенция'
        verbose_name_plural = 'Связи дисциплин и компетенций'

    def __str__(self):
        return f"{self.discipline.title} -> {self.competency.name} ({self.weight})"


class Prerequisite(models.Model):
    """Пререквизиты"""
    prereq_id = models.AutoField(primary_key=True)
    discipline = models.ForeignKey(
        Discipline,
        on_delete=models.CASCADE,
        related_name='prerequisites'
    )
    required_discipline = models.ForeignKey(
        Discipline,
        on_delete=models.CASCADE,
        related_name='required_for'
    )

    class Meta:
        db_table = 'prerequisites'
        unique_together = [['discipline', 'required_discipline']]
        verbose_name = 'Пререквизит'
        verbose_name_plural = 'Пререквизиты'

    def __str__(self):
        return f"Для '{self.discipline.title}' нужен '{self.required_discipline.title}'"


class StudentGoal(models.Model):
    """Цели и интересы студента"""
    goal_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='goals')
    goal_text = models.CharField(max_length=500, verbose_name="Текст цели")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="Дата постановки")

    class Meta:
        db_table = 'student_goals'
        verbose_name = 'Цель студента'
        verbose_name_plural = 'Цели студентов'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.full_name}: {self.goal_text[:50]}"


class StudentTrajectory(models.Model):
    """Индивидуальная траектория студента"""
    STATUS_CHOICES = [
        ('planned', 'Запланировано'),
        ('in_progress', 'В процессе'),
        ('completed', 'Завершено'),
        ('failed', 'Не сдано'),
    ]

    trajectory_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trajectories')
    discipline = models.ForeignKey(Discipline, on_delete=models.CASCADE)
    semester = models.IntegerField(verbose_name="Семестр")
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='planned',
        verbose_name="Статус"
    )
    grade = models.IntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Оценка"
    )
    added_manually = models.BooleanField(default=False, verbose_name="Добавлено вручную")

    class Meta:
        db_table = 'student_trajectory'
        unique_together = [['user', 'discipline']]
        verbose_name = 'Траектория студента'
        verbose_name_plural = 'Траектории студентов'
        ordering = ['semester']

    def __str__(self):
        return f"{self.user.full_name} - {self.discipline.title} ({self.get_status_display()})"


class Achievement(models.Model):
    """Внеучебные достижения"""
    STATUS_CHOICES = [
        ('pending', 'На проверке'),
        ('approved', 'Подтверждено'),
        ('rejected', 'Отклонено'),
    ]

    achievement_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='achievements')
    title = models.CharField(max_length=255, verbose_name="Название")
    description = models.TextField(verbose_name="Описание")
    file_path = models.CharField(max_length=500, blank=True, verbose_name="Путь к файлу")
    points = models.IntegerField(default=0, verbose_name="Баллы в рейтинг")
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending',
        verbose_name="Статус"
    )
    verified_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='verified_achievements',
        verbose_name="Проверил"
    )
    submitted_at = models.DateTimeField(default=timezone.now, verbose_name="Дата подачи")

    class Meta:
        db_table = 'achievements'
        verbose_name = 'Достижение'
        verbose_name_plural = 'Достижения'
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.user.full_name}: {self.title}"


class Badge(models.Model):
    """Цифровые бейджи"""
    SOURCE_CHOICES = [
        ('course', 'Курс'),
        ('achievement', 'Достижение'),
        ('rating', 'Рейтинг'),
    ]

    badge_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='badges')
    badge_name = models.CharField(max_length=255, verbose_name="Название бейджа")
    badge_icon = models.CharField(max_length=100, verbose_name="Иконка")
    source_type = models.CharField(max_length=15, choices=SOURCE_CHOICES, verbose_name="Источник")
    source_id = models.IntegerField(verbose_name="ID источника")
    awarded_at = models.DateTimeField(default=timezone.now, verbose_name="Дата выдачи")

    class Meta:
        db_table = 'badges'
        verbose_name = 'Бейдж'
        verbose_name_plural = 'Бейджи'
        ordering = ['-awarded_at']

    def __str__(self):
        return f"{self.user.full_name} - {self.badge_name}"


class RatingLog(models.Model):
    """История изменения рейтинга"""
    log_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='rating_logs')
    total_score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Итоговый балл")
    academic_component = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Академический балл")
    activity_component = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Балл за активность")
    speed_component = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Балл за скорость")
    calculated_at = models.DateTimeField(default=timezone.now, verbose_name="Дата расчета")
    position = models.IntegerField(null=True, blank=True, verbose_name="Место в рейтинге")

    class Meta:
        db_table = 'rating_log'
        verbose_name = 'Запись рейтинга'
        verbose_name_plural = 'История рейтинга'
        ordering = ['-calculated_at']
        indexes = [
            models.Index(fields=['user', '-calculated_at']),
        ]

    def __str__(self):
        return f"{self.user.full_name}: {self.total_score} ({self.calculated_at.date()})"


# Глобальные настройки рейтинга
class RatingSettings(models.Model):
    """Настройки формулы рейтинга"""
    id = models.AutoField(primary_key=True)
    academic_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0.60,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        verbose_name="Вес академической успеваемости"
    )
    activity_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0.20,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        verbose_name="Вес внеучебной активности"
    )
    speed_weight = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0.20,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        verbose_name="Вес скорости прохождения трека"
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="Кто изменил"
    )

    class Meta:
        db_table = 'rating_settings'
        verbose_name = 'Настройки рейтинга'
        verbose_name_plural = 'Настройки рейтинга'

    def save(self, *args, **kwargs):
        # Проверяем, что сумма весов = 1
        total = self.academic_weight + self.activity_weight + self.speed_weight
        if total != 1:
            raise ValueError("Сумма весов должна быть равна 1")
        super().save(*args, **kwargs)