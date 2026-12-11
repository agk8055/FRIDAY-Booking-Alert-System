import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import notifier


class TestTelegramFormatting(unittest.TestCase):
    def test_format_escapes_html_and_builds_inline_button(self):
        text, reply_markup = notifier.format_telegram_alert(
            movie_name="Fast & Furious <10>",
            city="Coimbatore",
            booking_url="https://in.bookmyshow.com/movies/coimbatore/test",
            extra_info="Detected at 22:00 & ready",
            theatres=["Broadway & Co", "INOX <Pro>"],
        )
        self.assertIn("Fast &amp; Furious &lt;10&gt;", text)
        self.assertIn("<b>Theatres:</b>", text)
        self.assertIn("  • Broadway &amp; Co", text)
        self.assertIn("  • INOX &lt;Pro&gt;", text)
        self.assertIn("<blockquote>ℹ️ Detected at 22:00 &amp; ready</blockquote>", text)
        self.assertEqual(
            reply_markup,
            {
                "inline_keyboard": [
                    [{"text": "🎟️ Book Tickets Now", "url": "https://in.bookmyshow.com/movies/coimbatore/test"}]
                ]
            },
        )

    def test_format_single_theatre(self):
        text, _ = notifier.format_telegram_alert(
            movie_name="Dune",
            city="Chennai",
            booking_url="https://in.bookmyshow.com/test",
            theatres=["Sathyam Cinemas"],
        )
        self.assertIn("🏛️ <b>Theatre:</b> Sathyam Cinemas", text)
        self.assertNotIn("<b>Theatres:</b>", text)

    def test_send_telegram_includes_reply_markup_and_link_preview(self):
        mock_resp = MagicMock(status_code=200)
        with patch.object(notifier._telegram_session, "post", return_value=mock_resp) as mock_post:
            ok = notifier.send_telegram(
                "hello",
                "tok",
                "123",
                reply_markup={"inline_keyboard": [[{"text": "Book", "url": "https://example.com"}]]},
                link_preview_url="https://in.bookmyshow.com/movies/kottayam/avengers-doomsday/ET00439706",
            )
        self.assertTrue(ok)
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertEqual(
            payload["link_preview_options"],
            {
                "is_disabled": False,
                "url": "https://in.bookmyshow.com/movies/kottayam/avengers-doomsday/ET00439706",
                "prefer_large_media": True,
            },
        )
        self.assertIn("reply_markup", payload)

    def test_dispatch_alerts_uses_preview_url_for_telegram_preview(self):
        mock_resp = MagicMock(status_code=200)
        with patch.object(notifier.config, "sound_alert", False), \
             patch.object(notifier.config, "windows_toast", False), \
             patch.object(notifier.config, "open_browser_on_open", False), \
             patch.object(notifier.config, "telegram_enabled", True), \
             patch.object(notifier.config, "telegram_bot_token", "tok"), \
             patch.object(notifier.config, "telegram_chat_id", "123"), \
             patch.object(notifier.config, "discord_enabled", False), \
             patch.object(notifier.config, "email_enabled", False), \
             patch.object(notifier._telegram_session, "post", return_value=mock_resp) as mock_post:
            notifier.dispatch_alerts(
                movie_name="Avengers: Doomsday",
                city="Kottayam",
                booking_url="https://in.bookmyshow.com/buytickets/avengers-doomsday-kottayam/movie-ktym-ET00439706-MT/20261218",
                preview_url="https://in.bookmyshow.com/movies/kottayam/avengers-doomsday/ET00439706",
            )
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(
            payload["link_preview_options"]["url"],
            "https://in.bookmyshow.com/movies/kottayam/avengers-doomsday/ET00439706",
        )
        self.assertEqual(
            payload["reply_markup"]["inline_keyboard"][0][0]["url"],
            "https://in.bookmyshow.com/buytickets/avengers-doomsday-kottayam/movie-ktym-ET00439706-MT/20261218",
        )


if __name__ == "__main__":
    unittest.main()
