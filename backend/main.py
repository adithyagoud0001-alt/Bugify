import os
import re
import json
import logging
import requests
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from groq import Groq
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, auth, firestore

# Load .env on startup
load_dotenv()

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(title="AI Code Review & Rewrite Agent")

# Add CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the 'frontend/assets' directory
app.mount("/assets", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend", "assets")), name="assets")

# Initialize Groq client
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

# --- Firebase Initialization ---
FIREBASE_SERVICE_ACCOUNT_PATH = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")
FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY")  # Web API Key from Firebase Console > Project Settings

db = None
firebase_initialized = False
try:
    if FIREBASE_SERVICE_ACCOUNT_PATH and os.path.exists(FIREBASE_SERVICE_ACCOUNT_PATH):
        cred = credentials.Certificate(FIREBASE_SERVICE_ACCOUNT_PATH)
        firebase_admin.initialize_app(cred)
        db = firestore.client()
        firebase_initialized = True
        logger.info("Firebase initialized successfully.")
    else:
        logger.warning("Firebase service account path not found. Auth and DB features will be disabled.")
except Exception as e:
    logger.error(f"Firebase initialization failed: {str(e)}")

# Firebase Auth REST API Base URL (for email/password operations)
FIREBASE_AUTH_URL = "https://identitytoolkit.googleapis.com/v1/accounts"

# ----- Pydantic Models -----

class CodeReviewRequest(BaseModel):
    code: str
    language: str
    focus_areas: list[str] = ["bugs", "security", "performance", "best_practices"]
    user_id: str | None = None

class CodeRewriteRequest(BaseModel):
    code: str
    language: str
    review_feedback: str | None = None
    user_id: str | None = None

class CodeReviewResponse(BaseModel):
    review_text: str
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    language: str
    suggestions: list[str]
    # Dev Intelligence Metrics
    maintainability_index: int = 50
    readability_score: int = 50
    security_score: int = 50
    performance_score: int = 50
    complexity_score: int = 50
    estimated_developer_maturity: str = "Unknown"
    design_pattern_suggestions: list[str] = []

class CodeRewriteResponse(BaseModel):
    original_code: str
    rewritten_code: str
    improvements: list[str]
    explanation: str
    language: str

class LoginRequest(BaseModel):
    email: str
    password: str

class LogoutRequest(BaseModel):
    access_token: str

class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str | None = None

class ResetPasswordRequest(BaseModel):
    email: str

class VerifyTokenRequest(BaseModel):
    access_token: str

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    code_context: str
    language: str

class ChatResponse(BaseModel):
    reply: str

class GenerateTestsRequest(BaseModel):
    code: str
    language: str

class GenerateTestsResponse(BaseModel):
    test_code: str
    explanation: str


# ----- Helper Functions -----

def parse_review_response(review_text: str) -> dict:
    critical_match = re.search(r'### 🔴 Critical Issues.*?(?=###|\Z)', review_text, re.DOTALL)
    high_match = re.search(r'### 🟠 High Priority.*?(?=###|\Z)', review_text, re.DOTALL)
    medium_match = re.search(r'### 🟡 Medium Priority.*?(?=###|\Z)', review_text, re.DOTALL)
    low_match = re.search(r'### 🟢 Low Priority.*?(?=###|\Z)', review_text, re.DOTALL)

    def count_bullets(text_section):
        if not text_section:
            return 0
        return len(re.findall(r'^[ \t]*[-•*][ \t]+', text_section, re.MULTILINE))

    critical_text = critical_match.group(0) if critical_match else ""
    high_text = high_match.group(0) if high_match else ""
    medium_text = medium_match.group(0) if medium_match else ""
    low_text = low_match.group(0) if low_match else ""

    def extract_metric(metric_name: str, default: int = 50) -> int:
        match = re.search(fr'(?:-\s*)?{metric_name}:\s*(\d+)', review_text, re.IGNORECASE)
        if match:
            return min(100, max(0, int(match.group(1))))
        return default

    maturity_match = re.search(r'(?:-\s*)?Estimated Developer Maturity:\s*([^\n]+)', review_text, re.IGNORECASE)
    estimated_developer_maturity = maturity_match.group(1).strip() if maturity_match else "Unknown"

    return {
        "critical_count": count_bullets(critical_text),
        "high_count": count_bullets(high_text),
        "medium_count": count_bullets(medium_text),
        "low_count": count_bullets(low_text),
        "maintainability_index": extract_metric("Maintainability Index"),
        "readability_score": extract_metric("Readability Score"),
        "security_score": extract_metric("Security Score"),
        "performance_score": extract_metric("Performance Score"),
        "complexity_score": extract_metric("Complexity Score"),
        "estimated_developer_maturity": estimated_developer_maturity
    }

def extract_suggestions(review_text: str) -> list[str]:
    sugg_match = re.search(r'## 💡 Suggestions for Improvement.*?(?=##|\Z)', review_text, re.DOTALL)
    if not sugg_match:
        return []
    sugg_text = sugg_match.group(0)
    lines = sugg_text.split('\n')
    suggestions = []
    for line in lines:
        line = line.strip()
        if line.startswith('- ') or line.startswith('• ') or line.startswith('* '):
            suggestions.append(line[2:].strip())
    return suggestions[:8]

def extract_design_patterns(review_text: str) -> list[str]:
    pattern_match = re.search(r'## 🏗️ Design & Architecture.*?(?=##|\Z)', review_text, re.DOTALL)
    if not pattern_match:
        return []
    pattern_text = pattern_match.group(0)
    lines = pattern_text.split('\n')
    patterns = []
    for line in lines:
        line = line.strip()
        if line.startswith('- ') or line.startswith('• ') or line.startswith('* '):
            patterns.append(line[2:].strip())
    return patterns[:4]

def read_html_file(filename: str) -> str:
    filepath = os.path.join(os.path.dirname(__file__), "..", "frontend", filename)
    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


# ----- Routes -----

@app.get("/", response_class=HTMLResponse)
async def serve_login():
    return read_html_file("login.html")

@app.get("/app", response_class=HTMLResponse)
async def serve_app():
    return read_html_file("index.html")

@app.get("/health")
async def health_check():
    groq_status = "connected" if groq_client else "error"
    firebase_status = "connected" if firebase_initialized else "error"
    return {"status": "ok", "groq": groq_status, "supabase": firebase_status}


# ----- Auth Endpoints -----

@app.post("/api/auth/login")
async def login(req: LoginRequest):
    if not FIREBASE_API_KEY:
        raise HTTPException(status_code=500, detail="Firebase API Key not configured")
    try:
        resp = requests.post(
            f"{FIREBASE_AUTH_URL}:signInWithPassword?key={FIREBASE_API_KEY}",
            json={"email": req.email, "password": req.password, "returnSecureToken": True},
            timeout=10
        )
        data = resp.json()
        if not resp.ok:
            raise Exception(data.get("error", {}).get("message", "Login failed"))
        return {
            "access_token": data["idToken"],
            "user_id": data["localId"],
            "email": data["email"]
        }
    except Exception as e:
        logger.error(f"Login failed: {str(e)}")
        raise HTTPException(status_code=401, detail="Invalid credentials. Please check your email and password.")

@app.post("/api/auth/logout")
async def logout(req: LogoutRequest):
    # Firebase ID tokens are stateless JWTs.
    # True server-side revocation requires revoking refresh tokens, which needs the Admin SDK.
    # For this app, logout is handled client-side by clearing sessionStorage.
    if firebase_initialized:
        try:
            decoded = auth.verify_id_token(req.access_token)
            auth.revoke_refresh_tokens(decoded['uid'])
        except Exception as e:
            logger.warning(f"Token revocation failed (non-critical): {str(e)}")
    return {"message": "Logged out successfully"}

@app.post("/api/auth/register")
async def register(req: RegisterRequest):
    if not FIREBASE_API_KEY:
        raise HTTPException(status_code=500, detail="Firebase API Key not configured")
    try:
        # Create the user via REST API
        resp = requests.post(
            f"{FIREBASE_AUTH_URL}:signUp?key={FIREBASE_API_KEY}",
            json={"email": req.email, "password": req.password, "returnSecureToken": True},
            timeout=10
        )
        data = resp.json()
        if not resp.ok:
            err_msg = data.get("error", {}).get("message", "Registration failed")
            raise Exception(err_msg)

        user_id = data["localId"]

        # Optionally update the display name via Admin SDK
        if firebase_initialized and req.name:
            try:
                auth.update_user(user_id, display_name=req.name)
            except Exception:
                pass  # Non-critical

        return {
            "message": "Registration successful",
            "access_token": data.get("idToken"),
            "user_id": user_id,
            "email": data["email"]
        }
    except Exception as e:
        logger.error(f"Registration failed: {str(e)}")
        err_str = str(e)
        if "EMAIL_EXISTS" in err_str:
            raise HTTPException(status_code=400, detail="User already registered with this email")
        raise HTTPException(status_code=400, detail=err_str)

@app.post("/api/auth/reset-password")
async def reset_password(req: ResetPasswordRequest):
    if not FIREBASE_API_KEY:
        raise HTTPException(status_code=500, detail="Firebase API Key not configured")
    try:
        resp = requests.post(
            f"{FIREBASE_AUTH_URL}:sendOobCode?key={FIREBASE_API_KEY}",
            json={"requestType": "PASSWORD_RESET", "email": req.email},
            timeout=10
        )
        if not resp.ok:
            data = resp.json()
            raise Exception(data.get("error", {}).get("message", "Reset failed"))
        return {"message": "Password reset email sent. Please check your inbox."}
    except Exception as e:
        logger.error(f"Password reset failed: {str(e)}")
        raise HTTPException(status_code=400, detail="Failed to send password reset email")

@app.get("/api/auth/google-url")
async def get_google_auth_url():
    # For Google OAuth with Firebase, the client-side Firebase SDK is the recommended approach.
    # We return a special signal to the frontend to use client-side sign-in.
    raise HTTPException(
        status_code=501,
        detail="Google OAuth with Firebase requires client-side Firebase SDK integration. Please use email/password login for now."
    )

@app.post("/api/auth/me")
async def get_user_me(req: VerifyTokenRequest):
    if not firebase_initialized:
        raise HTTPException(status_code=500, detail="Firebase not initialized")
    try:
        decoded_token = auth.verify_id_token(req.access_token)
        uid = decoded_token['uid']
        user_record = auth.get_user(uid)
        return {
            "user_id": uid,
            "email": user_record.email,
            "name": user_record.display_name or ""
        }
    except Exception as e:
        logger.error(f"Token verification failed: {str(e)}")
        raise HTTPException(status_code=401, detail="Invalid or expired token")


# ----- Core AI Endpoints -----

@app.post("/api/review", response_model=CodeReviewResponse)
async def review_code(req: CodeReviewRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    if not groq_client:
        raise HTTPException(status_code=500, detail="Groq API key not configured")

    focus_str = ", ".join(req.focus_areas)
    system_prompt = f"""You are an expert staff-level software engineer with 15+ years of experience at FAANG. 
Analyze the provided {req.language} code and give a comprehensive review. Identify deep nesting, duplicate code, and long methods.
Structure your response EXACTLY as follows:

## 📊 Overall Assessment
[2-3 sentence summary of overall code quality]

## 🤖 Dev Intelligence Metrics
Provide exactly these metrics scaled 0-100 (where 100 is best, except Complexity where 100 is highly complex/bad):
- Maintainability Index: [0-100]
- Readability Score: [0-100]
- Security Score: [0-100]
- Performance Score: [0-100]
- Complexity Score: [0-100]
- Estimated Developer Maturity: [Junior | Intermediate | Senior | Staff]

## 🏗️ Design & Architecture
- [Suggest refactoring deep nesting or long methods]
- [Suggest a specific Design Pattern e.g. "Consider applying Strategy Pattern here"]
- [Any other architectural flaw]

### 🔴 Critical Issues (Must Fix)
- [Each critical bug or security vulnerability as separate bullet]

### 🟠 High Priority
- [Each high priority item as separate bullet]

### 🟡 Medium Priority
- [Each medium priority item as separate bullet]

### 🟢 Low Priority
- [Each low priority item as separate bullet]

## 💡 Suggestions for Improvement
- [Actionable improvement suggestions for code logic]

Focus areas: {focus_str}
Be specific with line references where possible."""

    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": req.code}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.3,
            max_tokens=2000,
            top_p=0.9
        )

        review_text = chat_completion.choices[0].message.content
        parsed_stats = parse_review_response(review_text)
        suggestions = extract_suggestions(review_text)
        patterns = extract_design_patterns(review_text)

        # Save to Firestore if user_id is provided
        if db and req.user_id:
            try:
                db.collection("code_reviews").add({
                    "user_id": req.user_id,
                    "language": req.language,
                    "code_snippet": req.code[:500],
                    "critical_count": parsed_stats["critical_count"],
                    "high_count": parsed_stats["high_count"],
                    "medium_count": parsed_stats["medium_count"],
                    "low_count": parsed_stats["low_count"],
                    "review_text": review_text,
                    "created_at": firestore.SERVER_TIMESTAMP
                })
            except Exception as e:
                logger.error(f"Failed to save review to Firestore: {str(e)}")

        return CodeReviewResponse(
            review_text=review_text,
            critical_count=parsed_stats.get("critical_count", 0),
            high_count=parsed_stats.get("high_count", 0),
            medium_count=parsed_stats.get("medium_count", 0),
            low_count=parsed_stats.get("low_count", 0),
            language=req.language,
            suggestions=suggestions,
            maintainability_index=parsed_stats.get("maintainability_index", 50),
            readability_score=parsed_stats.get("readability_score", 50),
            security_score=parsed_stats.get("security_score", 50),
            performance_score=parsed_stats.get("performance_score", 50),
            complexity_score=parsed_stats.get("complexity_score", 50),
            estimated_developer_maturity=parsed_stats.get("estimated_developer_maturity", "Unknown"),
            design_pattern_suggestions=patterns
        )
    except Exception as e:
        logger.error(f"Groq review failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/rewrite", response_model=CodeRewriteResponse)
async def rewrite_code(req: CodeRewriteRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    if not groq_client:
        raise HTTPException(status_code=500, detail="Groq API key not configured")

    system_prompt = f"""You are an expert software engineer. Rewrite the following {req.language} code 
to fix all issues and follow best practices.

Respond with exactly two blocks. First, a JSON block containing your improvements and explanation. Second, a markdown code block containing the complete rewritten code.

Format exactly like this:
```json
{{
  "improvements": ["improvement 1", "improvement 2"],
  "explanation": "overall explanation of changes made"
}}
```
```{req.language.lower()}
# the complete rewritten code here
```

Requirements for rewritten code:
- Fix all bugs and security vulnerabilities
- Add proper error handling and input validation
- Add type hints (for Python) or proper typing
- Add comprehensive docstrings/comments
- Follow language-specific best practices and conventions
- Make it production-ready"""

    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": req.code + ("\n\nReview feedback to address:\n" + req.review_feedback if req.review_feedback else "")}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.3,
            max_tokens=2000,
            top_p=0.9
        )

        content = chat_completion.choices[0].message.content

        json_match = re.search(r'```(?:json)?\s*(.*?)\s*```', content, re.DOTALL)
        code_match = re.search(r'```(?:[a-zA-Z0-9\+#]+)?\s*(.*?)\s*```', content[json_match.end() if json_match else 0:], re.DOTALL)

        parsed_json = {}
        if json_match:
            try:
                parsed_json = json.loads(json_match.group(1).strip())
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse inner JSON: {str(e)}")

        rewritten_code_text = ""
        if code_match:
            rewritten_code_text = code_match.group(1).strip()
        else:
            if json_match:
                rewritten_code_text = content[json_match.end():].replace('```' + req.language.lower(), '').replace('```', '').strip()
            else:
                rewritten_code_text = content

        # Update Firestore if user_id is provided
        if db and req.user_id:
            try:
                reviews_ref = db.collection("code_reviews")
                recent = reviews_ref.where("user_id", "==", req.user_id).order_by("created_at", direction=firestore.Query.DESCENDING).limit(1).stream()
                for doc in recent:
                    doc.reference.update({"rewritten_code": rewritten_code_text})
                    break
            except Exception as e:
                logger.error(f"Failed to update rewrite in Firestore: {str(e)}")

        return CodeRewriteResponse(
            original_code=req.code,
            rewritten_code=rewritten_code_text,
            improvements=parsed_json.get("improvements", []),
            explanation=parsed_json.get("explanation", ""),
            language=req.language
        )
    except Exception as e:
        logger.error(f"Groq rewrite failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/history/{user_id}")
async def get_history(user_id: str):
    if not db:
        raise HTTPException(status_code=500, detail="Firebase Firestore not initialized")
    try:
        reviews_ref = db.collection("code_reviews")
        docs = reviews_ref.where("user_id", "==", user_id).order_by("created_at", direction=firestore.Query.DESCENDING).limit(20).stream()
        history = []
        for doc in docs:
            item = doc.to_dict()
            item["id"] = doc.id
            history.append(item)
        return {"history": history}
    except Exception as e:
        logger.error(f"Failed to get history: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve history")


@app.post("/api/chat", response_model=ChatResponse)
async def chat_with_codebase(req: ChatRequest):
    if not groq_client:
        raise HTTPException(status_code=500, detail="Groq API key not configured")

    system_prompt = f"""You are an expert AI pair programmer. The user is asking questions about the following {req.language} code. 
Be concise, accurate, and provide code examples when helpful.

Current Code Context:
```{req.language.lower()}
{req.code_context}
```
"""
    formatted_messages = [{"role": "system", "content": system_prompt}]
    for msg in req.messages:
        formatted_messages.append({"role": msg.role, "content": msg.content})

    try:
        chat_completion = groq_client.chat.completions.create(
            messages=formatted_messages,
            model="llama-3.3-70b-versatile",
            temperature=0.7,
            max_tokens=1000,
            top_p=0.9
        )
        reply = chat_completion.choices[0].message.content
        return ChatResponse(reply=reply)
    except Exception as e:
        logger.error(f"Groq chat failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/generate-tests", response_model=GenerateTestsResponse)
async def generate_unit_tests(req: GenerateTestsRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="Code cannot be empty")
    if not groq_client:
        raise HTTPException(status_code=500, detail="Groq API key not configured")

    framework = "pytest" if req.language.lower() in ["python", "py"] else "Jest"

    system_prompt = f"""You are an expert software engineer. Generate a comprehensive suite of unit tests for the following {req.language} code using {framework}.

Respond with EXACTLY two blocks. First, a JSON block containing a brief explanation of the testing strategy. Second, a markdown code block containing the complete unit tests.

Format exactly like this:
```json
{{
  "explanation": "Brief explanation of what edge cases and core paths are tested"
}}
```
```{req.language.lower()}
# the complete generated unit tests here
```"""

    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Generate tests for this code:\n\n{req.code}"}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.3,
            max_tokens=2000,
            top_p=0.9
        )

        content = chat_completion.choices[0].message.content

        json_match = re.search(r'```(?:json)?\s*(.*?)\s*```', content, re.DOTALL)
        code_match = re.search(r'```(?:[a-zA-Z0-9\+#]+)?\s*(.*?)\s*```', content[json_match.end() if json_match else 0:], re.DOTALL)

        parsed_json = {}
        if json_match:
            try:
                parsed_json = json.loads(json_match.group(1).strip())
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse inner JSON: {str(e)}")

        test_code_text = ""
        if code_match:
            test_code_text = code_match.group(1).strip()
        else:
            if json_match:
                test_code_text = content[json_match.end():].replace('```' + req.language.lower(), '').replace('```', '').strip()
            else:
                test_code_text = content

        return GenerateTestsResponse(
            test_code=test_code_text,
            explanation=parsed_json.get("explanation", "")
        )
    except Exception as e:
        logger.error(f"Groq test generation failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    print("✅ Login Page: http://localhost:8000")
    print("✅ Tool Page: http://localhost:8000/app")
    uvicorn.run(app, host="0.0.0.0", port=8000)
