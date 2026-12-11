"""Provider switches from Supabase are kept for a minute and renewed in the background."""

import os
import time
import unittest
from unittest.mock import patch

from app.services import supabase_auth


class _Settings:
    def __init__(self, external):
        self._external = external

    def json(self):
        return {"external": self._external}


class ProviderStatusCacheTest(unittest.TestCase):
    def setUp(self):
        supabase_auth._providers.update(value=None, at=0.0)
        self.addCleanup(supabase_auth._providers.update, value=None, at=0.0)

    def _wait_for_refresh(self):
        # The background refresh holds this lock until it is done.
        for _ in range(200):
            if supabase_auth._providers_refreshing.acquire(blocking=False):
                supabase_auth._providers_refreshing.release()
                return
            time.sleep(0.01)
        self.fail("background refresh did not finish")

    def test_answer_is_kept_for_a_minute(self):
        with patch.object(supabase_auth, "_request", return_value=_Settings({"google": True})) as request:
            self.assertEqual(supabase_auth.enabled_providers(), {"google": True})
            self.assertEqual(supabase_auth.enabled_providers(), {"google": True})
        self.assertEqual(request.call_count, 1)
        self.assertEqual(supabase_auth.PROVIDER_STATUS_SECONDS, 60)

    def test_old_answer_is_returned_at_once_and_renewed_in_background(self):
        supabase_auth._providers.update(value={"google": False}, at=time.monotonic() - 61)
        with patch.object(supabase_auth, "_request", return_value=_Settings({"google": True})) as request:
            self.assertEqual(supabase_auth.enabled_providers(), {"google": False})
            self._wait_for_refresh()
            self.assertEqual(supabase_auth.enabled_providers(), {"google": True})
        self.assertEqual(request.call_count, 1)

    def test_failed_refresh_keeps_the_last_answer_logs_and_retries_soon(self):
        supabase_auth._providers.update(value={"google": True}, at=time.monotonic() - 61)
        with patch.object(supabase_auth, "_request", side_effect=supabase_auth.AuthError("down")), \
             self.assertLogs("uvicorn.error", level="WARNING"):
            self.assertEqual(supabase_auth.enabled_providers(), {"google": True})
            self._wait_for_refresh()
        self.assertEqual(supabase_auth._providers["value"], {"google": True})
        age = time.monotonic() - supabase_auth._providers["at"]
        expected = supabase_auth.PROVIDER_STATUS_SECONDS - supabase_auth.PROVIDER_RETRY_SECONDS
        self.assertAlmostEqual(age, expected, delta=2)

    def test_warm_up_fetches_only_when_supabase_auth_is_configured(self):
        with patch.dict(os.environ, {"SUPABASE_AUTH_URL": "", "SUPABASE_ANON_KEY": ""}), \
             patch.object(supabase_auth, "_request") as request:
            supabase_auth.warm_up()
        request.assert_not_called()
        with patch.dict(os.environ, {"SUPABASE_AUTH_URL": "https://example.supabase.co", "SUPABASE_ANON_KEY": "anon-test"}), \
             patch.object(supabase_auth, "_request", return_value=_Settings({"google": True})):
            supabase_auth.warm_up()
            self._wait_for_refresh()
        self.assertEqual(supabase_auth._providers["value"], {"google": True})


if __name__ == "__main__":
    unittest.main()
