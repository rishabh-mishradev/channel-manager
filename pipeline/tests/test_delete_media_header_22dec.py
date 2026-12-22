# 22 Dec 2026: storage delete jad — khaali body ke saath
# Content-Type application/json jaane se Supabase har delete
# HTTP 400 se rok deta tha; purge/cleanup kabhi delete nahi
# kar paya. Ye test wahi kinara bandhta hai.
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supabase_sync  # noqa: E402

ENV = {"SUPABASE_URL": "https://example.supabase.co",
       "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_TEST_do_not_print"}


class DeleteMediaHeader(unittest.TestCase):
    def test_delete_bina_content_type(self):
        calls = []

        def fake(method, url, headers, body):
            calls.append((method, url, headers, body))
            return 200, "{}"

        client = supabase_sync.SupabaseState(env=dict(ENV),
                                            opener=fake)
        res = client.delete_media(
            "media-temp", "generation/job1/reel.mp4")
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(calls), 1)
        method, url, headers, body = calls[0]
        self.assertEqual(method, "DELETE")
        self.assertEqual(body, b"")
        self.assertNotIn("Content-Type", headers)
        self.assertIn("/storage/v1/object/media-temp/", url)


if __name__ == "__main__":
    unittest.main()
