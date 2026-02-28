# Bugify — AI Code Review & Rewrite Agent

An intelligent, full-stack web application designed to supercharge developer productivity. This agent performs in-depth code reviews, automatic code refactoring, conversational AI, and visual complexity analysis — all in one premium dark-themed dashboard.

## 🌟 Features

### 1. Advanced AI Code Review
- Submit code in 10+ languages (Python, JS, TS, Java, C++, Go, Rust, PHP, Ruby, Swift).
- Categorized feedback: 🔴 Critical, 🟠 High, 🟡 Medium, 🟢 Low.
- Focusable on Bugs, Performance, Security, and Best Practices.

### 2. Auto-Rewrite & Refactoring
- Automatically fixes all flagged issues and rewrites to production-readiness.
- Side-by-side view (Original vs. Rewritten) with full syntax highlighting.
- Lists all key improvements and architectural explanations.

### 3. Developer Intelligence Dashboard
- **Skill Estimator:** Rates code maturity (Junior → Staff Engineer).
- **Architecture Suggestions:** Recommends design patterns.
- **Radar Chart:** Before/after code quality visualization using Chart.js.

### 4. Complexity Analysis *(New)*
- Navigate via the **Complexity** tab or sidebar.
- Click **Analyze Complexity** to get AI-powered Big-O analysis.
- Displays Time & Space complexity (Average + Worst case) as summary cards.
- Renders **Time Complexity** and **Space Complexity** growth charts using Chart.js.
- Full AI markdown explanation with reasoning on loops, recursion, and data structures.

### 5. Talk to Your Codebase (Conversational RAG)
- Premium floating chat widget powered by Groq Llama 3.3.
- Ask questions about reviewed code, request rewrites, or clarify vulnerabilities.

### 6. Generate Unit Tests
- Instantly generates `pytest` or `Jest` test suites from any code snippet.
- Covers edge cases and core logic paths automatically.

### 7. Sidebar Navigation *(New)*
- Click the **☰ hamburger** icon in the top-left to open the sidebar.
- Navigate to all features: Code Review, Rewrite, Unit Tests, Complexity Analysis, Chat.

### 8. File Upload & Drag-and-Drop
- Click **Upload File** or drag a file onto the code editor.
- Auto-detects the programming language from the file extension.

### 9. Secure Authentication (Firebase)
- Email/Password sign-in and registration.
- Google OAuth integration.
- Secure session management via Firebase ID tokens.
- Back/Forward button protection prevents unauthorized access after logout.

---

## 🛠 Tech Stack

### Backend
| Component | Technology |
|---|---|
| Framework | FastAPI (Python) |
| AI Inference | Groq API — Llama-3.3-70b-versatile |
| Authentication | Firebase Authentication (REST API) |
| Database | Firebase Firestore (NoSQL) |
| Admin SDK | `firebase-admin` Python SDK |

### Frontend
| Component | Technology |
|---|---|
| Structure & Logic | HTML5, Vanilla JavaScript |
| Styling | Tailwind CSS (CDN) |
| Charts | Chart.js |
| Markdown & Syntax | Marked.js, Highlight.js |
| Icons | Font Awesome 6 |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.9+
- A [Groq](https://console.groq.com/) API Key
- A [Firebase](https://console.firebase.google.com/) Project

### 1. Clone & Install

```bash
cd backend
pip install -r requirements.txt
```

### 2. Set Up Firebase

1. Create a Firebase project at [console.firebase.google.com](https://console.firebase.google.com/).
2. Enable **Email/Password** authentication: `Authentication → Sign-in method → Email/Password → Enable`.
3. Create a **Firestore Database**: `Firestore Database → Create database → Test mode`.
4. Download a **Service Account Key**: `Project Settings → Service accounts → Generate new private key`.
5. Copy the **Web API Key**: `Project Settings → General → Your apps → Web API Key`.

### 3. Configure Environment

Create or update `backend/.env`:

```env
GROQ_API_KEY=your_groq_api_key

FIREBASE_SERVICE_ACCOUNT_PATH=C:/full/path/to/serviceAccountKey.json
FIREBASE_API_KEY=your_firebase_web_api_key
```

### 4. Run the App

```bash
# From the project root
python backend/main.py
```

Then open **[http://localhost:8000](http://localhost:8000)** in your browser.

---

## 📁 Project Structure

```
CodeRevGenAI/
├── backend/
│   ├── main.py              # FastAPI backend (Firebase Auth + Groq AI)
│   ├── requirements.txt
│   └── .env                 # API keys (not committed)
├── frontend/
│   ├── index.html           # Main app dashboard
│   ├── login.html           # Auth page
│   └── assets/
│       ├── login-bg.png     # Background image
│       └── favicon.png      # Custom robot icon
├── Procfile                 # For deployment
├── startup.sh
└── README.md
```

---

*Built with ❤️ for the Bugify Hackathon — Powered by Groq + Firebase*
