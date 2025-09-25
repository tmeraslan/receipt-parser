
#app/providers/openai_vision.py
from typing import Dict, Any, Optional
import uuid, base64, os, json, re
from datetime import datetime
from openai import OpenAI

# Env key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Missing OPENAI_API_KEY in environment")

client = OpenAI(api_key=OPENAI_API_KEY)

def _guess_mime_from_filename(filename: str) -> str:
    name = (filename or "").lower()
    if name.endswith((".png", ".apng")): return "image/png"
    if name.endswith((".webp",)):        return "image/webp"
    if name.endswith((".gif",)):         return "image/gif"
    if name.endswith((".heic", ".heif")):return "image/heic"
    return "image/jpeg"

def _strip_code_fences(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^\s*```(?:json|JSON)\s*", "", t)
    t = re.sub(r"\s*```\s*$", "", t)
    t = re.sub(r"^\s*```\s*", "", t)
    t = re.sub(r"\s*```\s*$", "", t)
    return t.strip()

def _extract_json_relaxed(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass

    cleaned = _strip_code_fences(text)
    try:
        return json.loads(cleaned)
    except Exception:
        pass

    m = re.search(r"\{(?:[^{}]|(?R))*\}", cleaned, flags=re.DOTALL)
    if m:
        return json.loads(m.group(0))
    raise ValueError("Could not parse JSON from model response")

def _to_float_or_none(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = re.sub(r"[^\d\.\-]", "", v.strip())
        if not s or s in (".", "-", "-."):
            return None
        try:
            return float(s)
        except Exception:
            return None
    return None

def _normalize_confidence(v: Any) -> float:
    if isinstance(v, (int, float)):
        x = float(v)
        return 0.0 if x < 0 else (1.0 if x > 1 else x)
    if isinstance(v, str):
        m = v.strip().lower()
        mapping = {
            "very high": 0.95, "high": 0.9,
            "medium": 0.7, "med": 0.7,
            "low": 0.5, "very low": 0.3
        }
        if m in mapping: return mapping[m]
        pct = re.sub(r"[^\d\.]", "", m)
        try:
            f = float(pct)
            return f/100.0 if f > 1.0 else f
        except Exception:
            return 0.6
    return 0.6

def _extract_iso_date_en(text: str) -> Optional[str]:
    """Best-effort date extraction in English, returns YYYY-MM-DD or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.replace("\u200f", " ").replace("\u200e", " ")

    # 1) Numeric forms: 01/09/2025, 1-9-25, 2025-09-01, 01.09.2025
    m = re.search(r"\b(\d{1,2})[./\-](\d{1,2})[./\-](\d{2,4})\b", t)
    if m:
        d, mth, y = m.groups()
        y = int(y);  y = y + 2000 if y < 100 else y
        try:
            return datetime(int(y), int(mth), int(d)).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # 2) ISO-like
    m = re.search(r"\b(20\d{2})[./\-](\d{1,2})[./\-](\d{1,2})\b", t)
    if m:
        y, mth, d = map(int, m.groups())
        try:
            return datetime(y, mth, d).strftime("%Y-%m-%d")
        except ValueError:
            pass

    # 3) English month names: 1 September 2025 / Sep 1, 2025
    months = {
        "january":1,"jan":1,"february":2,"feb":2,"march":3,"mar":3,"april":4,"apr":4,
        "may":5,"june":6,"jun":6,"july":7,"jul":7,"august":8,"aug":8,"september":9,"sep":9,"sept":9,
        "october":10,"oct":10,"november":11,"nov":11,"december":12,"dec":12
    }

    # e.g., 1 September 2025  /  1 Sep 2025
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{2,4})\b", t)
    if m:
        d, mon, y = m.groups()
        mon = mon.lower()
        if mon in months:
            y = int(y);  y = y + 2000 if y < 100 else y
            try:
                return datetime(y, months[mon], int(d)).strftime("%Y-%m-%d")
            except ValueError:
                pass

    # e.g., September 1, 2025  / Sep 1, 2025
    m = re.search(r"\b([A-Za-z]+)\s+(\d{1,2}),\s*(\d{2,4})\b", t)
    if m:
        mon, d, y = m.groups()
        mon = mon.lower()
        if mon in months:
            y = int(y);  y = y + 2000 if y < 100 else y
            try:
                return datetime(y, months[mon], int(d)).strftime("%Y-%m-%d")
            except ValueError:
                pass

    return None

async def parse(content: bytes, filename: str) -> Dict[str, Any]:
    """
    Sends an image to GPT Vision and extracts receipt data.
    The model is instructed to return ENGLISH-ONLY JSON and ISO date.
    """
    b64_img = base64.b64encode(content).decode("utf-8")
    mime = _guess_mime_from_filename(filename)

    prompt = (
        "You are a strict receipt parser.\n"
        "IMPORTANT INSTRUCTIONS:\n"
        "• Respond in ENGLISH ONLY.\n"
        "• Return ONLY valid JSON (no prose, no code fences, no markdown).\n"
        "• Use ISO date format YYYY-MM-DD.\n"
        "• Translate any extracted text into English, including the `raw_text` field.\n"
        "• If a field is unknown, set it to null (not an empty string).\n\n"
        "Extract these fields:\n"
        "- merchant (store/supplier name)\n"
        "- total_amount (numeric)\n"
        "- currency (ISO code like ILS, USD, EUR)\n"
        "- purchase_date (YYYY-MM-DD if present)\n"
        "- vat_amount (numeric if present, else null)\n"
        "- confidence (0..1)\n"
        "- raw_text (English translation of the full receipt text)\n\n"
        "Return JSON with keys exactly:\n"
        "receipt_id, merchant, total_amount, currency, purchase_date, vat_amount, confidence, raw_text"
    )

    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a receipt OCR and parser. Reply with pure JSON only, in English only."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_img}"}}
                ]
            }
        ],
        max_tokens=700,
        temperature=0.0,
    )

    text = resp.choices[0].message.content or ""

    try:
        parsed = _extract_json_relaxed(text)
    except Exception:
        parsed = {
            "merchant": None,
            "total_amount": None,
            "currency": None,
            "purchase_date": None,
            "vat_amount": None,
            "confidence": 0.6,
            "raw_text": "English translation unavailable",
        }

    # Normalize
    parsed["total_amount"] = _to_float_or_none(parsed.get("total_amount"))
    parsed["vat_amount"]   = _to_float_or_none(parsed.get("vat_amount"))

    cur = parsed.get("currency")
    parsed["currency"] = cur.strip().upper() if isinstance(cur, str) and cur.strip() else None

    parsed["confidence"] = _normalize_confidence(parsed.get("confidence"))

    if not isinstance(parsed.get("raw_text"), str):
        parsed["raw_text"] = "English translation unavailable"

    # Ensure ISO date (YYYY-MM-DD); try to infer from text if missing
    if not parsed.get("purchase_date"):
        guess = _extract_iso_date_en(parsed.get("raw_text", ""))
        if guess:
            parsed["purchase_date"] = guess

    rid = parsed.get("receipt_id")
    if not isinstance(rid, str) or not rid.strip():
        parsed["receipt_id"] = str(uuid.uuid4())

    return parsed
