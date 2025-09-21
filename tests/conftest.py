# tests/conftest.py
import os
import sys
import types
from pathlib import Path

# 1) הוסף את שורש הפרויקט ל-PYTHONPATH (כדי ש'import app' יעבוד)
ROOT = Path(__file__).resolve().parents[1]  # ../
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 2) טען משתני סביבה מתוך .env.test בלי תלות בתוספים
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env.test", override=False)
except Exception:
    # אם אין python-dotenv מותקן; לא חובה כי בהמשך נשים default
    pass

# 3) ודא שיש OPENAI_API_KEY (דמה) אם לא הוגדר (כדי לא ליפול בזמן import)
os.environ.setdefault("OPENAI_API_KEY", "dummy-key")

# 4) צור מודול מזויף "openai" אם הספרייה לא מותקנת, כדי ש-import לא יקרוס
if "openai" not in sys.modules:
    fake_openai = types.ModuleType("openai")

    class _FakeCompletions:
        def create(self, *a, **kw):
            class _Resp:
                class _Msg:
                    content = "{}"
                choices = [type("C", (), {"message": _Msg()})()]
            return _Resp()

    class _FakeChat:
        def __init__(self):
            self.completions = _FakeCompletions()

    class _FakeClient:
        def __init__(self, *a, **kw):
            self.chat = _FakeChat()

    fake_openai.OpenAI = _FakeClient
    sys.modules["openai"] = fake_openai
