from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class Teacher(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    qualification = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['user__username']
    
    def __str__(self):
        return f"Teacher: {self.user.get_full_name() or self.user.username}"
    
    def total_quizzes(self):
        return self.quiz_set.count()

class Student(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    roll_number = models.CharField(max_length=50, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['user__username']
    
    def __str__(self):
        return f"Student: {self.user.get_full_name() or self.user.username}"
    
    def total_attempts(self):
        return self.examattempt_set.count()
    
    def average_score(self):
        attempts = self.examattempt_set.all()
        if attempts:
            total = sum([a.marks_obtained for a in attempts])
            avg = total / len(attempts)
            return round(avg, 2)
        return 0

class Quiz(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    subject = models.CharField(max_length=100, blank=True)
    total_marks = models.IntegerField(validators=[MinValueValidator(1)])
    duration_minutes = models.IntegerField(default=10, validators=[MinValueValidator(1)])
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='quizzes')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Quizzes'
    
    def __str__(self):
        return self.title
    
    def is_available(self):
        now = timezone.now()
        return self.start_time <= now <= self.end_time and self.is_active
    
    def total_questions(self):
        return self.question_set.count()
    
    def total_attempts(self):
        return self.examattempt_set.count()

class Question(models.Model):
    QUESTION_TYPES = [
        ('MCQ', 'Multiple Choice'),
        ('TF', 'True/False'),
    ]
    
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    option_a = models.CharField(max_length=200)
    option_b = models.CharField(max_length=200)
    option_c = models.CharField(max_length=200, blank=True)
    option_d = models.CharField(max_length=200, blank=True)
    correct_option = models.CharField(max_length=1, choices=[('A','A'), ('B','B'), ('C','C'), ('D','D')])
    marks = models.IntegerField(default=1, validators=[MinValueValidator(1)])
    question_type = models.CharField(max_length=3, choices=QUESTION_TYPES, default='MCQ')
    
    class Meta:
        ordering = ['quiz', 'id']
    
    def __str__(self):
        return f"{self.quiz.title} - Q{self.id}: {self.question_text[:50]}"

class ExamAttempt(models.Model):
    STATUS_CHOICES = [
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('ABANDONED', 'Abandoned'),
        ('CHEATING', 'Cheating Detected'),
    ]
    
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_attempts')
    marks_obtained = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    attempt_time = models.DateTimeField(auto_now_add=True)
    completion_time = models.DateTimeField(null=True, blank=True)
    
    # Cheating detection fields
    cheating_detected = models.BooleanField(default=False)
    cheating_count = models.IntegerField(default=0)
    noface_count = models.IntegerField(default=0)
    faces_count = models.IntegerField(default=0)
    mobile_count = models.IntegerField(default=0)
    eyes_count = models.IntegerField(default=0)
    client_count = models.IntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='IN_PROGRESS')
    
    # Store answers as JSON
    answers = models.JSONField(default=dict, blank=True)
    
    class Meta:
        ordering = ['-attempt_time']
        unique_together = ['quiz', 'student']  # Prevent multiple attempts
    
    def __str__(self):
        return f"{self.student.user.username} - {self.quiz.title} ({self.attempt_time.date()})"
    
    def percentage(self):
        if self.quiz.total_marks:
            return (self.marks_obtained / self.quiz.total_marks) * 100
        return 0

class Snapshot(models.Model):
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='snapshots')
    image = models.ImageField(upload_to='snapshots/%Y/%m/%d/')
    timestamp = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['timestamp']
    
    def __str__(self):
        return f"Snapshot for {self.attempt.student.user.username} at {self.timestamp.strftime('%H:%M:%S')}"