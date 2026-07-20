from django.contrib import admin
from .models import Teacher, Student, Quiz, Question, ExamAttempt

@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'qualification', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email', 'qualification']
    raw_id_fields = ['user']
    date_hierarchy = 'created_at'

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'roll_number', 'total_attempts', 'average_score']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email', 'roll_number']
    raw_id_fields = ['user']
    date_hierarchy = 'created_at'
    
    def total_attempts(self, obj):
        return obj.exam_attempts.count()
    total_attempts.short_description = 'Total Attempts'
    
    def average_score(self, obj):
        attempts = obj.exam_attempts.all()
        if attempts:
            avg = sum([a.marks_obtained for a in attempts]) / len(attempts)
            return f"{avg:.2f}%"
        return "N/A"
    average_score.short_description = 'Avg Score'

@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'teacher', 'subject', 'total_marks', 'duration_minutes', 'start_time', 'end_time', 'is_active']
    list_filter = ['subject', 'is_active', 'start_time', 'end_time', 'teacher']
    search_fields = ['title', 'description', 'subject']
    raw_id_fields = ['teacher']
    date_hierarchy = 'start_time'
    list_editable = ['is_active']
    fieldsets = (
        ('Basic Information', {
            'fields': ('teacher', 'title', 'description', 'subject')
        }),
        ('Quiz Settings', {
            'fields': ('total_marks', 'duration_minutes', 'passing_marks')
        }),
        ('Schedule', {
            'fields': ('start_time', 'end_time', 'is_active')
        }),
    )

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ['id', 'quiz', 'question_text_preview', 'marks', 'question_type']
    list_filter = ['quiz', 'question_type', 'marks']
    search_fields = ['question_text', 'quiz__title']
    raw_id_fields = ['quiz']
    
    def question_text_preview(self, obj):
        return obj.question_text[:50] + '...' if len(obj.question_text) > 50 else obj.question_text
    question_text_preview.short_description = 'Question'

@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ['id', 'student', 'quiz', 'marks_obtained', 'percentage', 'status', 'attempt_time']
    list_filter = ['status', 'attempt_time', 'quiz']
    search_fields = ['student__user__username', 'quiz__title']
    raw_id_fields = ['student', 'quiz']
    date_hierarchy = 'attempt_time'
    list_editable = ['status']
    readonly_fields = ['attempt_time']
    
    def percentage(self, obj):
        if obj.quiz and obj.quiz.total_marks:
            perc = (obj.marks_obtained / obj.quiz.total_marks) * 100
            return f"{perc:.1f}%"
        return "N/A"
    percentage.short_description = 'Percentage'
    
    fieldsets = (
        ('Attempt Information', {
            'fields': ('student', 'quiz', 'attempt_time')
        }),
        ('Results', {
            'fields': ('marks_obtained', 'answers', 'status')
        }),
    )