from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from .models import Teacher, Student, Quiz, Question, ExamAttempt, Snapshot
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils import timezone
from datetime import datetime
from django.db import models
import cv2
import base64
import os
import uuid
import json
import random
import numpy as np

# NotebookLM AI Assistant
import google.generativeai as genai
import re

# Initialize NotebookLM
class NotebookLMAssistant:
    def __init__(self):
        genai.configure(api_key=settings.NOTEBOOKLM_API_KEY)
        self.model = genai.GenerativeModel('gemini-pro')
    
    def generate_quiz(self, topic, num_questions=5, difficulty="medium"):
        prompt = f"""
        Create a quiz on the topic: {topic}
        
        Requirements:
        - {num_questions} multiple choice questions
        - Difficulty level: {difficulty}
        - Each question should have 4 options (A, B, C, D)
        - Mark the correct answer
        
        Return in this JSON format:
        {{
            "quiz_title": "Title based on topic",
            "questions": [
                {{
                    "question": "Question text",
                    "options": {{
                        "A": "Option A",
                        "B": "Option B", 
                        "C": "Option C",
                        "D": "Option D"
                    }},
                    "correct_answer": "A",
                    "explanation": "Why this answer is correct"
                }}
            ]
        }}
        """
        
        try:
            response = self.model.generate_content(prompt)
            json_str = self._extract_json(response.text)
            return json.loads(json_str)
        except Exception as e:
            return {"error": str(e)}
    
    def _extract_json(self, text):
        json_pattern = r'\{.*\}|\[.*\]'
        matches = re.findall(json_pattern, text, re.DOTALL)
        return matches[0] if matches else "{}"

# Create assistant instance
notebook_assistant = NotebookLMAssistant()

# ---------------- Home / Logout ----------------
def home(request):
    return render(request, 'home.html')

def welcome(request):
    return render(request, 'welcome.html')

def custom_logout(request):
    logout(request)
    return redirect('welcome')

# ---------------- Teacher Register/Login ----------------
def teacher_register(request):
    if request.method == "POST":
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')

        if password != password2:
            return render(request, 'teacher_register.html', {'error': 'Passwords do not match'})
        if User.objects.filter(username=username).exists():
            return render(request, 'teacher_register.html', {'error': 'Username already exists'})
        if User.objects.filter(email=email).exists():
            return render(request, 'teacher_register.html', {'error': 'Email already exists'})

        user = User.objects.create_user(username=username, email=email, password=password)
        Teacher.objects.create(user=user)
        return redirect('teacher_login')
    return render(request, 'teacher_register.html')


def teacher_login(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user and hasattr(user, 'teacher_profile'):
            login(request, user)
            return redirect("teacher_dashboard")
        return render(request, "teacher_login.html", {"error": "Invalid credentials or not a teacher"})
    return render(request, "teacher_login.html")


@login_required
def teacher_dashboard(request):
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return redirect('teacher_login')
    
    quizzes = Quiz.objects.filter(teacher=teacher).order_by('-created_at')
    total_students = Student.objects.count()
    total_attempts = ExamAttempt.objects.filter(quiz__teacher=teacher).count()
    
    context = {
        'quizzes': quizzes,
        'total_students': total_students,
        'total_attempts': total_attempts,
        'active_quizzes': quizzes.filter(is_active=True).count()
    }
    return render(request, 'teacher_dashboard.html', context)


# ---------------- Student Register/Login ----------------
def student_register(request):
    if request.method == "POST":
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')
        
        if password != password2:
            return render(request, 'student_register.html', {'error': 'Passwords do not match'})
        if User.objects.filter(username=username).exists():
            return render(request, 'student_register.html', {'error': 'Username already exists'})
        if User.objects.filter(email=email).exists():
            return render(request, 'student_register.html', {'error': 'Email already exists'})

        user = User.objects.create_user(username=username, email=email, password=password)
        Student.objects.create(user=user)
        return redirect('student_login')
    return render(request, 'student_register.html')


def student_login(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user and hasattr(user, 'student_profile'):
            login(request, user)
            return redirect("student_dashboard")
        return render(request, "student_login.html", {"error": "Invalid credentials or not a student"})
    return render(request, "student_login.html")


@login_required
def student_dashboard(request):
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        return redirect('student_login')
    
    now = timezone.now()
    available_quizzes = Quiz.objects.filter(
        start_time__lte=now, 
        end_time__gte=now,
        is_active=True
    ).order_by('start_time')
    
    completed_attempts = ExamAttempt.objects.filter(student=student)
    completed_quiz_ids = completed_attempts.values_list('quiz_id', flat=True)
    
    context = {
        'student': student,
        'quizzes': available_quizzes.exclude(id__in=completed_quiz_ids),
        'completed_count': completed_attempts.count(),
        'recent_attempts': completed_attempts.order_by('-attempt_time')[:5]
    }
    return render(request, 'student_dashboard.html', context)


# ---------------- Quiz & Questions ----------------
@login_required
def create_quiz(request):
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return redirect('teacher_login')
        
    if request.method == "POST":
        title = request.POST.get("title")
        description = request.POST.get("description", "")
        subject = request.POST.get("subject", "")
        total_marks = request.POST.get("total_marks")
        duration_minutes = int(request.POST.get("duration_minutes", 10))
        start_time = request.POST.get("start_time")
        end_time = request.POST.get("end_time")
        
        try:
            start_time = datetime.fromisoformat(start_time)
            end_time = datetime.fromisoformat(end_time)
            
            if start_time >= end_time:
                return render(request, "create_quiz.html", {"error": "End time must be after start time"})
                
        except:
            return render(request, "create_quiz.html", {"error": "Invalid datetime format"})
            
        Quiz.objects.create(
            title=title,
            description=description,
            subject=subject,
            total_marks=total_marks,
            start_time=start_time,
            end_time=end_time,
            teacher=teacher,
            duration_minutes=duration_minutes,
            is_active=True
        )
        return redirect("teacher_dashboard")
    return render(request, "create_quiz.html")


@login_required
def add_questions(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    
    if quiz.teacher.user != request.user:
        return redirect('teacher_dashboard')
        
    questions = Question.objects.filter(quiz=quiz)
    
    if request.method == "POST":
        question_text = request.POST.get("question_text")
        option_a = request.POST.get("option_a")
        option_b = request.POST.get("option_b")
        option_c = request.POST.get("option_c")
        option_d = request.POST.get("option_d")
        correct_option = request.POST.get("correct_option")
        
        if not all([question_text, option_a, option_b, correct_option]):
            return render(request, 'add_questions.html', {
                'quiz': quiz, 
                'questions': questions,
                'error': 'Please fill all required fields'
            })
            
        Question.objects.create(
            quiz=quiz,
            question_text=question_text,
            option_a=option_a,
            option_b=option_b,
            option_c=option_c,
            option_d=option_d,
            correct_option=correct_option
        )
        return redirect('add_questions', quiz_id=quiz.id)
        
    return render(request, 'add_questions.html', {'quiz': quiz, 'questions': questions})


# ---------------- AI QUIZ GENERATOR ----------------
@login_required
def ai_generate_quiz(request):
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return redirect('teacher_login')
    
    if request.method == "GET":
        return render(request, 'ai_quiz_generator.html')
    
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            topic = data.get('topic')
            num_questions = int(data.get('num_questions', 5))
            
            # ✅ Har request par naya instance banao
            from .notebooklm import NotebookLMAssistant
            ai = NotebookLMAssistant()
            
            # ✅ Quiz generate karo
            result = ai.generate_quiz(topic, num_questions)
            
            if "error" in result:
                return JsonResponse({"error": result["error"]}, status=500)
            
            return JsonResponse({
                "success": True,
                "quiz": result
            })
            
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
    
    return JsonResponse({"error": "Invalid request"}, status=400)
@login_required
def ai_save_quiz(request):
    # Check if user is teacher
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return JsonResponse({"error": "Unauthorized"}, status=403)
    
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            quiz_data = data.get('quiz_data')
            title = data.get('title', 'AI Generated Quiz')
            subject = data.get('subject', 'General')
            duration = int(data.get('duration', 30))
            
            # Create quiz
            quiz = Quiz.objects.create(
                title=title,
                description=f"AI Generated Quiz on {subject}",
                subject=subject,
                total_marks=len(quiz_data.get('questions', [])),
                duration_minutes=duration,
                start_time=timezone.now(),
                end_time=timezone.now() + timezone.timedelta(days=7),
                teacher=teacher,
                is_active=True
            )
            
            # Add questions
            for q_data in quiz_data.get('questions', []):
                Question.objects.create(
                    quiz=quiz,
                    question_text=q_data['question'],
                    option_a=q_data['options']['A'],
                    option_b=q_data['options']['B'],
                    option_c=q_data['options'].get('C', ''),
                    option_d=q_data['options'].get('D', ''),
                    correct_option=q_data['correct_answer']
                )
            
            return JsonResponse({
                "success": True,
                "quiz_id": quiz.id,
                "message": f"Quiz created with {len(quiz_data.get('questions', []))} questions"
            })
            
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
    
    return JsonResponse({"error": "Invalid request"}, status=400)


# ---------------- Take Quiz with AI Monitoring ----------------
@login_required
def take_quiz(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    
    now = timezone.now()
    if not (quiz.start_time <= now <= quiz.end_time and quiz.is_active):
        return render(request, 'quiz_unavailable.html', {'quiz': quiz})
    
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        return redirect('student_login')
    
    if ExamAttempt.objects.filter(quiz=quiz, student=student).exists():
        return render(request, 'already_attempted.html', {'quiz': quiz})
    
    questions = list(Question.objects.filter(quiz=quiz))
    random.shuffle(questions)
    
    previous_alerts = ExamAttempt.objects.filter(
        quiz=quiz, 
        student=student, 
        cheating_detected=True
    ).count()

    if request.method == "POST":
        score = 0
        cheating_detected = request.POST.get("cheating_detected") == "true"
        
        for question in questions:
            selected_option = request.POST.get(f"question_{question.id}")
            if selected_option == question.correct_option:
                score += 1

        attempt = ExamAttempt.objects.create(
            quiz=quiz,
            student=student,
            marks_obtained=score,
            cheating_detected=cheating_detected,
            status='COMPLETED',
            completion_time=timezone.now()
        )

        max_alerts_reached = previous_alerts + (1 if cheating_detected else 0) >= 3
        return render(request, "quiz_result.html", {
            "quiz": quiz,
            "score": score,
            "total": len(questions),
            "cheating_detected": cheating_detected,
            "attempt_number": previous_alerts + 1,
            "max_alerts_reached": max_alerts_reached
        })

    return render(request, "take_quiz.html", {
        "quiz": quiz,
        "questions": questions,
        "previous_alerts": previous_alerts,
        "duration": quiz.duration_minutes * 60
    })


# ---------------- Snapshot & AI Cheating Detection ----------------
@login_required
@csrf_exempt
def save_snapshot(request, quiz_id):
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            image_data = data.get("image")
            
            if not image_data:
                return JsonResponse({"error": "No image data"}, status=400)
                
            format, imgstr = image_data.split(';base64,')
            img_bytes = base64.b64decode(imgstr)

            filename = f"{uuid.uuid4()}.png"
            relative_path = f"snapshots/{filename}"
            full_path = os.path.join(settings.MEDIA_ROOT, relative_path)
            
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "wb") as f:
                f.write(img_bytes)

            # Get detection results
            cheating_detected, face_count, mobile_detected, eye_closed = detect_cheating_ai(full_path)

            try:
                student = request.user.student_profile
                attempt = ExamAttempt.objects.filter(
                    quiz_id=quiz_id, 
                    student=student,
                    status='IN_PROGRESS'
                ).last()
                
                if attempt:
                    Snapshot.objects.create(
                        attempt=attempt, 
                        image=relative_path
                    )
                    
                    # Only increment count if cheating detected AND not already counted
                    if cheating_detected and not getattr(attempt, 'last_alert_sent', False):
                        attempt.cheating_count += 1
                        attempt.last_alert_sent = True
                        if attempt.cheating_count >= 3:
                            attempt.cheating_detected = True
                        attempt.save()
                    elif not cheating_detected:
                        # Reset the flag when no cheating detected
                        attempt.last_alert_sent = False
                        attempt.save()
                        
            except (Student.DoesNotExist, ExamAttempt.DoesNotExist):
                pass

            # Send response
            return JsonResponse({
                "message": "Snapshot saved",
                "cheating_detected": cheating_detected,
                "faces_detected": face_count,
                "mobile_detected": mobile_detected,
                "eye_closed": eye_closed
            })
            
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
            
    return JsonResponse({"error": "Invalid request"}, status=400)                   

import cv2
import numpy as np
import os
from django.conf import settings

def detect_cheating_ai(image_path):
    """
    Advanced AI cheating detection:
    - Face detection (multiple faces)
    - Mobile phone detection (improved)
    - Eye closure detection
    """
    img = cv2.imread(image_path)
    if img is None:
        return False, 0, False, False

    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Load classifiers
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')
    
    # ============ 1. FACE DETECTION ============
    faces = face_cascade.detectMultiScale(gray, 1.3, 5, minSize=(80, 80))
    face_count = len(faces)
    
    # Multiple faces = cheating
    multiple_faces = face_count > 1
    
    # ============ 2. MOBILE PHONE DETECTION (IMPROVED) ============
    mobile_detected = False
    
    # Resize for faster processing
    resized = cv2.resize(img, (640, 480))
    h, w = resized.shape[:2]
    
    # Method 1: Detect bright rectangular areas (phone screen)
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    v_channel = hsv[:, :, 2]
    
    # Look for very bright areas (phone screen glow)
    _, bright_mask = cv2.threshold(v_channel, 220, 255, cv2.THRESH_BINARY)
    
    # Find contours of bright areas
    bright_contours, _ = cv2.findContours(bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    for contour in bright_contours:
        area = cv2.contourArea(contour)
        # Phone screen area typically between 5000 and 40000 pixels
        if 5000 < area < 40000:
            x, y, cw, ch = cv2.boundingRect(contour)
            aspect_ratio = cw / ch if ch > 0 else 0
            
            # Phone screen aspect ratio (typical phones: 1.5 to 2.5)
            if 1.2 < aspect_ratio < 3.0:
                # Check if this bright area is not a face
                is_face = False
                for (fx, fy, fw, fh) in faces:
                    if abs(x - fx) < 100 and abs(y - fy) < 100:
                        is_face = True
                        break
                
                if not is_face:
                    mobile_detected = True
                    break
    
    # Method 2: Detect rectangular shapes with typical phone dimensions
    if not mobile_detected:
        gray_resized = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray_resized, 50, 150)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if 8000 < area < 50000:
                peri = cv2.arcLength(contour, True)
                approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
                
                # Phone typically has 4 corners
                if len(approx) == 4:
                    x, y, cw, ch = cv2.boundingRect(contour)
                    aspect_ratio = cw / ch if ch > 0 else 0
                    
                    if 1.2 < aspect_ratio < 3.0:
                        mobile_detected = True
                        break
    
    # ============ 3. EYE CLOSURE DETECTION ============
    eye_closed = False
    if face_count == 1:
        (x, y, w, h) = faces[0]
        roi_gray = gray[y:y+h, x:x+w]
        
        # Detect eyes
        eyes = eye_cascade.detectMultiScale(roi_gray, 1.1, 4, minSize=(20, 20))
        
        # If less than 2 eyes detected, eyes might be closed
        if len(eyes) < 2:
            eye_closed = True
    else:
        eye_closed = False
    
    # Final cheating detection
    cheating_detected = multiple_faces or mobile_detected or eye_closed
    
    return cheating_detected, face_count, mobile_detected, eye_closed
# ---------------- Quiz Result ----------------
@login_required
def quiz_result(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        return redirect('student_login')
        
    attempts = ExamAttempt.objects.filter(quiz=quiz, student=student).order_by('-attempt_time')
    latest_attempt = attempts.first()
    
    if not latest_attempt:
        return redirect('student_dashboard')
        
    context = {
        "quiz": quiz,
        "attempt_number": attempts.count(),
        "score": latest_attempt.marks_obtained,
        "total": quiz.total_marks,
        "percentage": (latest_attempt.marks_obtained / quiz.total_marks) * 100 if quiz.total_marks else 0,
        "cheating_detected": latest_attempt.cheating_detected,
        "max_alerts_reached": attempts.filter(cheating_detected=True).count() >= 3
    }
    return render(request, "quiz_result.html", context)


# ---------------- Teacher Monitoring ----------------
@login_required
def quiz_monitoring(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    
    if quiz.teacher.user != request.user:
        return redirect('teacher_dashboard')
    
    attempts = ExamAttempt.objects.filter(quiz=quiz, status='IN_PROGRESS')

    # Line 565 - COLON ADD KARO YAHAN
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':  # ← Colon yahan hai
        students_data = []
        for attempt in attempts:
            snapshot = Snapshot.objects.filter(attempt=attempt).last()
            students_data.append({
                'id': attempt.student.id,
                'username': attempt.student.user.username,
                'cheating_detected': attempt.cheating_detected,
                'cheating_count': attempt.cheating_count,
                'latest_snapshot': snapshot.image.url if snapshot and snapshot.image else None
            })
        return JsonResponse({'students': students_data, 'total': len(students_data)})

    return render(request, 'quiz_monitoring.html', {'quiz': quiz, 'attempts': attempts})
# ---------------- Edit / Delete Questions ----------------
@login_required
def edit_question(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    
    if question.quiz.teacher.user != request.user:
        return redirect('teacher_dashboard')
        
    quiz = question.quiz
    
    if request.method == "POST":
        question.question_text = request.POST.get("question_text")
        question.option_a = request.POST.get("option_a")
        question.option_b = request.POST.get("option_b")
        question.option_c = request.POST.get("option_c")
        question.option_d = request.POST.get("option_d")
        question.correct_option = request.POST.get("correct_option")
        question.save()
        return redirect('add_questions', quiz_id=quiz.id)
        
    return render(request, 'edit_question.html', {'question': question})


@login_required
def delete_question(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    
    if question.quiz.teacher.user != request.user:
        return redirect('teacher_dashboard')
        
    quiz_id = question.quiz.id
    question.delete()
    return redirect('add_questions', quiz_id=quiz_id)
# ---------------- View Results (Teacher) ----------------
@login_required
def view_results(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    
    if quiz.teacher.user != request.user:
        return redirect('teacher_dashboard')
    
    attempts = ExamAttempt.objects.filter(quiz=quiz).order_by('-marks_obtained')
    
    total_students = attempts.count()
    avg_score = attempts.aggregate(models.Avg('marks_obtained'))['marks_obtained__avg'] or 0
    passed = attempts.filter(marks_obtained__gte=quiz.total_marks * 0.4).count()
    
    context = {
        'quiz': quiz,
        'attempts': attempts,
        'total_students': total_students,
        'avg_score': round(avg_score, 2),
        'pass_rate': round((passed / total_students * 100) if total_students > 0 else 0, 2)
    }
    return render(request, 'view_results.html', context)# ---------------- Fetch Snapshots (AJAX) ----------------
@login_required
def fetch_student_snapshots(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id)
    attempts = ExamAttempt.objects.filter(quiz=quiz)
    
    data = []
    for attempt in attempts:
        snapshots = Snapshot.objects.filter(attempt=attempt).order_by('-timestamp')[:5]
        snapshot_urls = [s.image.url for s in snapshots if s.image]
        
        data.append({
            "id": attempt.student.id,
            "username": attempt.student.user.username,
            "snapshots": snapshot_urls,
            "cheating_detected": attempt.cheating_detected,
            "cheating_count": attempt.cheating_count,
            "status": attempt.status
        })
    return JsonResponse({"students": data})
@login_required
def edit_quiz(request, quiz_id):
    """Edit quiz details"""
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return redirect('teacher_login')
    
    quiz = get_object_or_404(Quiz, id=quiz_id, teacher=teacher)
    
    if request.method == "POST":
        quiz.title = request.POST.get('title')
        quiz.subject = request.POST.get('subject')
        quiz.duration_minutes = int(request.POST.get('duration'))
        quiz.total_marks = int(request.POST.get('total_marks'))
        quiz.save()
        return redirect('teacher_dashboard')
    
    return render(request, 'edit_quiz.html', {'quiz': quiz})

@login_required
def delete_quiz(request, quiz_id):
    """Delete quiz"""
    try:
        teacher = request.user.teacher_profile
    except Teacher.DoesNotExist:
        return redirect('teacher_login')
    
    quiz = get_object_or_404(Quiz, id=quiz_id, teacher=teacher)
    quiz.delete()
    return redirect('teacher_dashboard')
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.template.loader import render_to_string
from django.contrib import messages
from django.conf import settings

def password_reset_request(request):
    """Password reset request page"""
    if request.method == "POST":
        email = request.POST.get('email')
        users = User.objects.filter(email=email)
        
        if users.exists():
            for user in users:
                # Generate reset token
                token = default_token_generator.make_token(user)
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                
                # Build reset link
                reset_link = request.build_absolute_uri(
                    f'/password-reset/{uid}/{token}/'
                )
                
                # Send email
                subject = "Password Reset Request - Vision Exam"
                message = f"""
                Hello {user.username},
                
                You requested to reset your password. Click the link below:
                
                {reset_link}
                
                If you didn't request this, please ignore this email.
                
                Thanks,
                Vision Exam Team
                """
                
                try:
                    send_mail(
                        subject,
                        message,
                        settings.EMAIL_HOST_USER,
                        [email],
                        fail_silently=False,
                    )
                    messages.success(request, "Password reset link sent to your email!")
                    return redirect('password_reset_done')
                except:
                    messages.error(request, "Error sending email. Please try again.")
        else:
            messages.error(request, "No account found with this email address.")
    
    return render(request, 'password_reset_request.html')


def password_reset_confirm(request, uidb64, token):
    """Password reset confirmation page"""
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    
    if user is not None and default_token_generator.check_token(user, token):
        if request.method == "POST":
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')
            
            if password1 != password2:
                messages.error(request, "Passwords don't match!")
                return render(request, 'password_reset_confirm.html', {'validlink': True})
            
            if len(password1) < 8:
                messages.error(request, "Password must be at least 8 characters!")
                return render(request, 'password_reset_confirm.html', {'validlink': True})
            
            # Set new password
            user.set_password(password1)
            user.save()
            
            messages.success(request, "Password changed successfully!")
            return redirect('password_reset_complete')
        
        return render(request, 'password_reset_confirm.html', {'validlink': True})
    else:
        return render(request, 'password_reset_confirm.html', {'validlink': False})


def password_reset_done(request):
    """Password reset done page"""
    return render(request, 'password_reset_done.html')


def password_reset_complete(request):
    """Password reset complete page"""
    import secrets
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings

# Temporary token storage (in production use database)
reset_tokens = {}

def teacher_forgot_password(request):
    """Send password reset email"""
    if request.method == "POST":
        email = request.POST.get('email')
        try:
            user = User.objects.get(email=email)
            # Check if user has teacher profile
            if hasattr(user, 'teacher_profile'):
                # Generate reset token
                token = secrets.token_urlsafe(32)
                reset_tokens[token] = {
                    'user_id': user.id,
                    'expires': timezone.now() + timezone.timedelta(hours=24)
                }
                
                # Send email
                reset_link = request.build_absolute_uri(f'/teacher/reset-password/{token}/')
                subject = 'Password Reset Request - Vision Exam'
                message = f'''
Hello {user.username},

You requested to reset your password. Click the link below to reset it:

{reset_link}

This link expires in 24 hours.

If you didn't request this, please ignore this email.

Best regards,
Vision Exam Team
'''
                
                try:
                    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [email])
                except:
                    # If email fails, print to console
                    print(f"Password reset link for {email}: {reset_link}")
                
                return render(request, 'teacher_forgot_password.html', {
                    'message': 'Password reset link sent to your email!',
                    'message_type': 'success'
                })
            else:
                return render(request, 'teacher_forgot_password.html', {
                    'message': 'No teacher account found with this email.',
                    'message_type': 'error'
                })
        except User.DoesNotExist:
            return render(request, 'teacher_forgot_password.html', {
                'message': 'No account found with this email.',
                'message_type': 'error'
            })
    
    return render(request, 'teacher_forgot_password.html')

def teacher_reset_password(request, token):
    """Reset password with token"""
    # Check if token exists and not expired
    token_data = reset_tokens.get(token)
    if not token_data:
        return render(request, 'teacher_forgot_password.html', {
            'message': 'Invalid or expired reset link.',
            'message_type': 'error'
        })
    
    if token_data['expires'] < timezone.now():
        del reset_tokens[token]
        return render(request, 'teacher_forgot_password.html', {
            'message': 'Reset link has expired. Please request a new one.',
            'message_type': 'error'
        })
    
    if request.method == "POST":
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        
        if new_password != confirm_password:
            return render(request, 'teacher_reset_password.html', {
                'error': 'Passwords do not match.'
            })
        
        if len(new_password) < 6:
            return render(request, 'teacher_reset_password.html', {
                'error': 'Password must be at least 6 characters.'
            })
        
        # Update password
        user = User.objects.get(id=token_data['user_id'])
        user.set_password(new_password)
        user.save()
        
        # Delete used token
        del reset_tokens[token]
        
        return redirect('teacher_login')
    
    return render(request, 'teacher_reset_password.html')
import secrets
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings

def teacher_forgot_password(request):
    """Send password reset email"""
    if request.method == "POST":
        email = request.POST.get('email')
        try:
            user = User.objects.get(email=email)
            if hasattr(user, 'teacher_profile'):
                # Generate reset token
                token = secrets.token_urlsafe(32)
                
                # Store token (temporary - use database in production)
                request.session[f'reset_token_{token}'] = {
                    'user_id': user.id,
                    'expires': (timezone.now() + timezone.timedelta(hours=24)).isoformat()
                }
                
                # Send email
                reset_link = request.build_absolute_uri(f'/teacher/reset-password/{token}/')
                
                # For testing, print to console
                print(f"Password reset link for {email}: {reset_link}")
                
                return render(request, 'teacher_forgot_password.html', {
                    'message': 'Password reset link sent to your email!',
                    'message_type': 'success'
                })
            else:
                return render(request, 'teacher_forgot_password.html', {
                    'message': 'No teacher account found with this email.',
                    'message_type': 'error'
                })
        except User.DoesNotExist:
            return render(request, 'teacher_forgot_password.html', {
                'message': 'No account found with this email.',
                'message_type': 'error'
            })
    
    return render(request, 'teacher_forgot_password.html')


def teacher_reset_password(request, token):
    """Reset password with token"""
    # Check token in session
    token_key = f'reset_token_{token}'
    token_data = request.session.get(token_key)
    
    if not token_data:
        return render(request, 'teacher_forgot_password.html', {
            'message': 'Invalid or expired reset link.',
            'message_type': 'error'
        })
    
    # Check expiry
    expires = timezone.datetime.fromisoformat(token_data['expires'])
    if expires < timezone.now():
        del request.session[token_key]
        return render(request, 'teacher_forgot_password.html', {
            'message': 'Reset link has expired. Please request a new one.',
            'message_type': 'error'
        })
    
    if request.method == "POST":
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        
        if new_password != confirm_password:
            return render(request, 'teacher_reset_password.html', {
                'error': 'Passwords do not match.'
            })
        
        if len(new_password) < 6:
            return render(request, 'teacher_reset_password.html', {
                'error': 'Password must be at least 6 characters.'
            })
        
        # Update password
        user = User.objects.get(id=token_data['user_id'])
        user.set_password(new_password)
        user.save()
        
        # Delete used token
        del request.session[token_key]
        
        return redirect('teacher_login')
    
    return render(request, 'teacher_reset_password.html')