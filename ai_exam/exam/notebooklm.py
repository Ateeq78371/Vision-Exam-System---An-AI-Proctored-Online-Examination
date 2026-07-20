import requests
import json
import re
from django.conf import settings

class NotebookLMAssistant:
    def __init__(self):
        self.api_key = settings.NOTEBOOKLM_API_KEY
        
    def generate_quiz(self, topic, num_questions=5, difficulty="medium"):
        prompt = f"""Create a quiz on {topic} with {num_questions} multiple choice questions.
Each question must have 4 options (A,B,C,D) and mark the correct answer.

Return ONLY this JSON format, nothing else:
{{
    "quiz_title": "Quiz on {topic}",
    "questions": [
        {{
            "question": "Question here",
            "options": {{"A": "opt1", "B": "opt2", "C": "opt3", "D": "opt4"}},
            "correct_answer": "A",
            "explanation": "Why correct"
        }}
    ]
}}"""
        
        # FIRST - Check available models
        try:
            list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={self.api_key}"
            list_response = requests.get(list_url)
            
            if list_response.status_code == 200:
                models_data = list_response.json()
                available_models = []
                
                print("\n✅ Available models:")
                for model in models_data.get('models', []):
                    model_name = model['name'].replace('models/', '')
                    if 'generateContent' in str(model.get('supportedGenerationMethods', [])):
                        available_models.append(model_name)
                        print(f"  - {model_name}")
                
                # Try each available model
                for model_name in available_models:
                    try:
                        print(f"\nTrying model: {model_name}")
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.api_key}"
                        
                        data = {
                            "contents": [{
                                "parts": [{"text": prompt}]
                            }]
                        }
                        
                        response = requests.post(url, json=data)
                        
                        if response.status_code == 200:
                            result = response.json()
                            text = result['candidates'][0]['content']['parts'][0]['text']
                            
                            json_match = re.search(r'\{.*\}', text, re.DOTALL)
                            if json_match:
                                print(f"✅ Success with model: {model_name}")
                                return json.loads(json_match.group())
                        else:
                            print(f"❌ Failed: {response.status_code}")
                    except:
                        continue
        except:
            pass
        
        # Fallback to hardcoded models
        models_to_try = [
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-1.5-flash",
            "gemini-1.5-pro", 
            "gemini-pro",
            "gemini-1.0-pro"
        ]
        
        for model in models_to_try:
            try:
                print(f"\nTrying fallback model: {model}")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"
                
                data = {
                    "contents": [{
                        "parts": [{"text": prompt}]
                    }]
                }
                
                response = requests.post(url, json=data)
                
                if response.status_code == 200:
                    result = response.json()
                    text = result['candidates'][0]['content']['parts'][0]['text']
                    
                    json_match = re.search(r'\{.*\}', text, re.DOTALL)
                    if json_match:
                        return json.loads(json_match.group())
                else:
                    print(f"Response: {response.status_code} - {response.text}")
            except Exception as e:
                print(f"Error: {e}")
                continue
        
        return {"error": "No working model found"}