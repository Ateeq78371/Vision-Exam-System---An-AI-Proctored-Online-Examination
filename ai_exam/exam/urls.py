from django.urls import path
from . import views
from django.contrib.auth.views import LogoutView

urlpatterns = [
    # Teacher 
    # Teacher registration
    path('teacher/register/', views.teacher_register, name='teacher_register'),
    path('teacher/login/', views.teacher_login, name='teacher_login'),
    path('teacher/dashboard/', views.teacher_dashboard, name='teacher_dashboard'),
    path('create-quiz/', views.create_quiz, name='create_quiz'),
    path('add-questions/<int:quiz_id>/', views.add_questions, name='add_questions'),
    path('edit-question/<int:question_id>/', views.edit_question, name='edit_question'),
    path('delete-question/<int:question_id>/', views.delete_question, name='delete_question'),
    path('teacher/view-results/<int:quiz_id>/', views.view_results, name='view_results'),
    path('teacher/quiz-monitoring/<int:quiz_id>/', views.quiz_monitoring, name='quiz_monitoring'),
    path('teacher/save-snapshot/<int:quiz_id>/', views.save_snapshot, name='save_snapshot'),
    path('quiz/result/<int:quiz_id>/', views.quiz_result, name='quiz_result'),
    path('fetch-snapshots/<int:quiz_id>/', views.fetch_student_snapshots, name='fetch_student_snapshots'),
    path('ai/generate-quiz/', views.ai_generate_quiz, name='ai_quiz_generator'),
    path('ai/save-quiz/', views.ai_save_quiz, name='ai_save_quiz'),
    # AI Quiz Generator - DONO naam add karo

   path('ai/generate-quiz/', views.ai_generate_quiz, name='ai_generate_quiz'),  # Ye bhi
   path('ai/generate-quiz/', views.ai_generate_quiz, name='ai_quiz_generator'),  # Ye bhi
    

    # Home
    path('', views.welcome, name='welcome'),
    path('', views.home, name='home'),  # Ya path('', views.welcome, name='welcome')

    # Student URLs
    # Student 
    path('student/register/', views.student_register, name='student_register'),
    path('student/login/', views.student_login, name='student_login'),
    path('student/dashboard/', views.student_dashboard, name='student_dashboard'),
    path('student/take-quiz/<int:quiz_id>/', views.take_quiz, name='take_quiz'),

    # Logout
     path('logout/', views.custom_logout, name='logout'),
     # Password Reset URLs
    path('password-reset/', views.password_reset_request, name='password_reset'),
    path('password-reset/<uidb64>/<token>/', views.password_reset_confirm, name='password_reset_confirm'),
    path('password-reset/done/', views.password_reset_done, name='password_reset_done'),
    path('password-reset/complete/', views.password_reset_complete, name='password_reset_complete'),
    path('teacher/forgot-password',views.teacher_forgot_password,name='teacher_forgot_password'),
    path('teacher/reset-password/<str:token>/',views.teacher_reset_password,name='teacher_reset_password'),
    
     
]        