import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import bms_api  # noqa: E402
from checker import BMSChecker  # noqa: E402
from config import TargetItem, TheatreTarget  # noqa: E402


class TestBmsApiModule(unittest.TestCase):
    def test_parse_regions_payload_with_utf8_bom_and_aliases(self):
        payload = {
            "BookMyShow": {
                "TopCities": [
                    {
                        "RegionCode": "COIM",
                        "RegionName": "Coimbatore",
                        "RegionSlug": "coimbatore",
                        "Lat": "11.0168",
                        "Long": "76.9558",
                        "GeoHash": "t9y",
                        "Alias": ["kovai:Coimbatore", "cbe:Coimbatore"],
                    }
                ]
            }
        }
        raw_bom = ("\ufeff" + json.dumps(payload)).encode("utf-8")
        mapping = bms_api.parse_regions_payload(raw_bom)
        self.assertEqual(mapping["coimbatore"], ("COIM", "coimbatore", "11.0168", "76.9558", "t9y"))
        self.assertEqual(mapping["kovai"], ("COIM", "coimbatore", "11.0168", "76.9558", "t9y"))
        self.assertEqual(mapping["cbe"], ("COIM", "coimbatore", "11.0168", "76.9558", "t9y"))

    def test_resolve_bms_region_static_and_dynamic(self):
        self.assertEqual(
            bms_api.resolve_bms_region("Kochi"),
            ("KOCH", "kochi", "9.932", "76.267", "t9z"),
        )
        self.assertEqual(
            bms_api.resolve_bms_region("Delhi NCR"),
            ("NCR", "delhi-ncr", "28.613", "77.209", "ttn"),
        )
        mock_session = MagicMock()
        mock_session.get.side_effect = RuntimeError("offline")
        bms_api._REGIONS_CACHE = None
        self.assertIsNone(bms_api.resolve_bms_region("UnknownCityXYZ", session=mock_session))

    def test_parse_api_payload_showtimes_sections_and_regional_name(self):
        payload = {
            "data": {
                "header": {"title": {"text": "Hail Mary"}},
                "additionalData": {"eventCode": "ET00526356", "dateCode": "20261130"},
                "showtimeWidgets": [
                    {
                        "type": "groupList",
                        "data": [
                            {
                                "type": "venueGroup",
                                "data": [
                                    {
                                        "type": "venue-card",
                                        "additionalData": {
                                            "venueCode": "VMHE",
                                            "regionalName": "Vanitha Cineplex Edappally",
                                        },
                                        "showtimes": [],
                                        "showtimesSections": [
                                            {
                                                "showtimes": [
                                                    {
                                                        "title": "06:30 PM",
                                                        "cta": {"analytics": {"format": "LUXE"}},
                                                        "additionalData": {
                                                            "sessionId": "101",
                                                            "showDateCode": "20261130",
                                                            "showTimeCode": "1830",
                                                            "availStatus": "3",
                                                            "categories": [
                                                                {"priceDesc": "GOLD", "curPrice": "200", "availStatus": "3"}
                                                            ],
                                                        },
                                                    }
                                                ]
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        }
        parsed = bms_api.parse_api_payload(payload)
        self.assertEqual(parsed.movie_name, "Hail Mary")
        self.assertEqual(len(parsed.venues), 1)
        self.assertEqual(parsed.venues[0].venue_code, "VMHE")
        self.assertEqual(parsed.venues[0].venue_name, "Vanitha Cineplex Edappally")
        self.assertEqual(parsed.venues[0].showtimes[0].screen_attr, "LUXE")
        self.assertEqual(parsed.venues[0].showtimes[0].date_code, "20261130")


class TestHybridCheckerApiTier(unittest.TestCase):
    def setUp(self):
        with patch.dict("os.environ", {"USE_BMS_API": "true", "USE_CURL_CFFI": "true"}):
            self.checker = BMSChecker(headless=True)
        self.target = TargetItem(
            url="https://in.bookmyshow.com/movies/kochi/avengers-doomsday/ET00439706",
            target_theatres=[
                TheatreTarget(
                    raw_input="https://in.bookmyshow.com/cinemas/kochi/vanitha-cineplex-rgb-laser-4k-3d-atmos-edappally/buytickets/VMHE"
                ),
                TheatreTarget(
                    raw_input="https://in.bookmyshow.com/cinemas/KOCH/padma-cinema-kochi/buytickets/PMCE"
                ),
            ],
            target_date="20261217",
        )

    def test_api_error_screen_returns_not_open_without_fallback(self):
        error_payload = {
            "data": {
                "additionalData": {"eventCode": "ET00439706", "dateCode": "20261130"},
                "bottomSheetData": {
                    "format-selector": {
                        "widgets": [
                            {
                                "type": "vertical-text-list",
                                "data": [{"text": "Avengers: Doomsday", "styleId": "bottomsheet-subtitle"}],
                            }
                        ]
                    }
                },
                "showtimeWidgets": [{"type": "errorScreen", "data": [{"errorCode": "1a.6b.1103"}]}],
            }
        }
        mock_session = MagicMock()
        mock_session.get.return_value = MagicMock(status_code=200, json=lambda: error_payload)

        with patch.object(self.checker, "_get_api_session", return_value=mock_session), \
             patch.object(self.checker, "_check_movie_page_curl") as mock_html, \
             patch.object(self.checker, "_check_movie_page") as mock_chrome:
            result = self.checker.check_target(self.target)

        self.assertFalse(result.is_open)
        self.assertEqual(result.movie_name, "Avengers: Doomsday")
        self.assertEqual(result.details.get("engine"), "bms_api")
        mock_html.assert_not_called()
        mock_chrome.assert_not_called()

    def test_api_matches_target_theatre_and_variant_format(self):
        base_payload = {
            "data": {
                "header": {"title": {"text": "Avengers: Doomsday"}},
                "additionalData": {"eventCode": "ET00439706", "dateCode": "20261217"},
                "bottomSheetData": {
                    "format-selector": {
                        "widgets": [
                            {
                                "type": "chip-list",
                                "data": [
                                    {"cta": {"additionalData": {"eventCode": "ET00439706"}}},
                                    {"cta": {"additionalData": {"eventCode": "ET00526329"}}},
                                ],
                            }
                        ]
                    }
                },
                "showtimeWidgets": [],
            }
        }
        variant_payload = {
            "data": {
                "header": {"title": {"text": "Avengers: Doomsday"}},
                "additionalData": {"eventCode": "ET00526329", "dateCode": "20261217"},
                "showtimeWidgets": [
                    {
                        "type": "groupList",
                        "data": [
                            {
                                "type": "venueGroup",
                                "data": [
                                    {
                                        "type": "venue-card",
                                        "additionalData": {
                                            "venueCode": "VMHE",
                                            "venueName": "Vanitha Cineplex RGB Laser 4K 3D Atmos: Edappally",
                                        },
                                        "showtimes": [
                                            {
                                                "title": "09:30 PM",
                                                "additionalData": {
                                                    "sessionId": "555",
                                                    "showDateCode": "20261217",
                                                    "showTimeCode": "2130",
                                                    "availStatus": "3",
                                                    "categories": [],
                                                },
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        }
        mock_session = MagicMock()
        mock_session.get.side_effect = [
            MagicMock(status_code=200, json=lambda: base_payload),
            MagicMock(status_code=200, json=lambda: variant_payload),
        ]

        with patch.object(self.checker, "_get_api_session", return_value=mock_session):
            result = self.checker.check_target(self.target)

        self.assertTrue(result.is_open)
        self.assertEqual(result.details.get("engine"), "bms_api")
        self.assertEqual(len(result.matched_theatres), 1)
        self.assertIn("VMHE", result.matched_theatres[0])

    def test_api_sole_date_mismatch_does_not_false_positive(self):
        mismatched_payload = {
            "data": {
                "header": {"title": {"text": "Avengers: Doomsday"}},
                "additionalData": {"eventCode": "ET00439706", "dateCode": "20261130"},
                "showtimeWidgets": [
                    {
                        "type": "groupList",
                        "data": [
                            {
                                "type": "venueGroup",
                                "data": [
                                    {
                                        "type": "venue-card",
                                        "additionalData": {"venueCode": "VMHE", "venueName": "Vanitha Cineplex"},
                                        "showtimes": [
                                            {
                                                "title": "07:00 PM",
                                                "additionalData": {
                                                    "sessionId": "1",
                                                    "showDateCode": "20261130",
                                                    "showTimeCode": "1900",
                                                    "availStatus": "3",
                                                },
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        }
        mock_session = MagicMock()
        mock_session.get.return_value = MagicMock(status_code=200, json=lambda: mismatched_payload)

        with patch.object(self.checker, "_get_api_session", return_value=mock_session):
            result = self.checker.check_target(self.target)

        self.assertFalse(result.is_open)
        self.assertEqual(result.matched_theatres, [])

    def test_api_403_falls_back_to_html_tier(self):
        mock_session = MagicMock()
        mock_session.get.return_value = MagicMock(status_code=403, json=lambda: {})
        fallback_result = MagicMock(is_open=False, movie_name="Avengers: Doomsday")

        with patch.object(self.checker, "_get_api_session", return_value=mock_session), \
             patch.object(self.checker, "_get_curl_session", return_value=MagicMock()), \
             patch.object(self.checker, "_check_movie_page_curl", return_value=fallback_result) as mock_html:
            result = self.checker.check_target(self.target)

        self.assertIs(result, fallback_result)
        mock_html.assert_called_once()


if __name__ == "__main__":
    unittest.main()
