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

    def test_format_telegram_alert_includes_formatted_target_date(self):
        text, _ = notifier.format_telegram_alert(
            movie_name="Avengers: Doomsday",
            city="Kochi",
            booking_url="https://in.bookmyshow.com/movies/kochi/buytickets/ET00439706/20261218",
            theatres=["Padma Cinema Kochi [PMCE]"],
            target_date="20261218",
        )
        self.assertIn("📅 <b>Date:</b> 18 Dec 2026", text)

    def test_format_telegram_alert_omits_date_when_empty(self):
        text, _ = notifier.format_telegram_alert(
            movie_name="Avengers: Doomsday",
            city="Kochi",
            booking_url="https://in.bookmyshow.com/movies/kochi/buytickets/ET00439706",
        )
        self.assertNotIn("📅 <b>Date:</b>", text)

    def test_dispatch_alerts_passes_target_date_to_telegram(self):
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
                city="Kochi",
                booking_url="https://in.bookmyshow.com/movies/kochi/buytickets/ET00439706/20261218",
                target_date="20261218",
            )
        payload = mock_post.call_args.kwargs["json"]
        self.assertIn("📅 <b>Date:</b> 18 Dec 2026", payload["text"])


class TestMonitorDateLogging(unittest.TestCase):
    def test_monitor_loop_logs_target_date_and_passes_to_dispatch(self):
        import monitor
        from config import TargetItem
        from checker import CheckResult

        target = TargetItem(
            url="https://in.bookmyshow.com/movies/kochi/avengers-doomsday/ET00439706",
            target_date="20261218",
        )
        fake_result = CheckResult(
            is_open=True,
            movie_name="Avengers: Doomsday",
            city="Kochi",
            status_text="🎟️ BOOKINGS OPEN in Kochi for 18 Dec 2026! [⚡ bms_api]",
            booking_url="https://in.bookmyshow.com/movies/kochi/buytickets/ET00439706/20261218",
            matched_theatres=["Padma Cinema Kochi [PMCE]"],
        )

        with patch.object(monitor.BMSChecker, "check_target", return_value=fake_result), \
             patch.object(monitor, "dispatch_alerts") as mock_dispatch, \
             patch.object(monitor.logger, "info") as mock_log_info, \
             patch("builtins.open", unittest.mock.mock_open()):
            monitor.monitor_loop(targets=[target], interval=60, run_once=True)

        logged_messages = [call.args[0] for call in mock_log_info.call_args_list if call.args]
        self.assertTrue(any("18 Dec 2026" in msg and "[Kochi | 📅 18 Dec 2026]" in msg for msg in logged_messages))
        self.assertTrue(any("BOOKING IS OPEN" in msg and "for 18 Dec 2026" in msg for msg in logged_messages))
        self.assertEqual(mock_dispatch.call_args.kwargs.get("target_date"), "20261218")


if __name__ == "__main__":
    unittest.main()
