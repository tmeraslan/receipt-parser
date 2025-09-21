# tests/test_openai_vision.py
import unittest
from unittest.mock import patch, MagicMock
from app.providers.openai_vision import parse

class TestParse(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dummy_image = b"dummy_image_bytes"
        self.filename = "receipt.png"

    async def test_parse_valid_json(self):
        mock_content = '{"merchant":"Store","total_amount":12.5,"currency":"usd","receipt_id":"abc123"}'
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = mock_content

        with patch("app.providers.openai_vision.client.chat.completions.create", return_value=mock_resp):
            result = await parse(self.dummy_image, self.filename)
        self.assertEqual(result["merchant"], "Store")
        self.assertEqual(result["total_amount"], 12.5)
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["receipt_id"], "abc123")

    async def test_parse_invalid_json(self):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = "not a json"

        with patch("app.providers.openai_vision.client.chat.completions.create", return_value=mock_resp):
            result = await parse(self.dummy_image, self.filename)
        self.assertIsNone(result["merchant"])
        self.assertEqual(result["confidence"], 0.6)
        self.assertEqual(result["raw_text"], "English translation unavailable")
        self.assertIsInstance(result["receipt_id"], str)

    async def test_parse_currency_normalization(self):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = '{"currency":" eur "}'
        with patch("app.providers.openai_vision.client.chat.completions.create", return_value=mock_resp):
            result = await parse(self.dummy_image, self.filename)
        self.assertEqual(result["currency"], "EUR")

    async def test_parse_confidence_high(self):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = '{"confidence":"high"}'
        with patch("app.providers.openai_vision.client.chat.completions.create", return_value=mock_resp):
            result = await parse(self.dummy_image, self.filename)
        self.assertEqual(result["confidence"], 0.9)

    async def test_parse_date_from_raw_text(self):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = '{"raw_text":"Paid on 01/09/2025"}'
        with patch("app.providers.openai_vision.client.chat.completions.create", return_value=mock_resp):
            result = await parse(self.dummy_image, self.filename)
        self.assertEqual(result["purchase_date"], "2025-09-01")
