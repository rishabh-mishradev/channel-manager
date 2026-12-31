# pipeline/tests/test_song_factory_hardening_15dec.py
import sys
import os
import unittest
import hashlib
from datetime import datetime, timezone, timedelta

# Ensure module is importable from repo layout.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import song_factory as sf

IST = timezone(timedelta(hours=5, minutes=30))


class TestCanonicalLyricsRecord(unittest.TestCase):
    def test_string_input_rejected(self):
        with self.assertRaises(TypeError):
            sf.canonical_lyrics_record('shok', 'T')

    def test_section_only_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['[Verse]'], 'T')

    def test_singing_blank_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', singing_lines=[''])

    def test_singing_none_mixed(self):
        rec = sf.canonical_lyrics_record(['abhi shok ke liye likhta hu', 'kabhi jarurat ban jayegi'], 'T',
                                         singing_lines=[None, 'custom'])
        self.assertEqual(rec['singing_source'], 'mixed')
        self.assertEqual(rec['lines'][1]['singing_text'], 'custom')

    def test_pronunciation_version_range(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=-1)
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=0)
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=1001)
        # valid
        sf.canonical_lyrics_record(['line'], 'T', pronunciation_version=1)

    def test_title_nul_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['line'], 'T\x00itle')

    def test_long_line_rejected(self):
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(['x' * 2001], 'T')

    def test_total_cap_rejected(self):
        # 1 Jan: cap 50000 -> 200000 (lambi script/song support)
        lines = ['x' * 2000] * 101  # 202000 > 200000
        with self.assertRaises(ValueError):
            sf.canonical_lyrics_record(lines, 'T')

    def test_valid_record_sha_and_status(self):
        lines = ['abhi shok ke liye likhta hu', '[Chorus]', 'kabhi jarurat ban jayegi']
        rec = sf.canonical_lyrics_record(lines, 'Title', author='Author')
        self.assertEqual(rec['status'], 'approved-lyrics')
        expected_sha = hashlib.sha256('\n'.join(lines).encode()).hexdigest()
        self.assertEqual(rec['display_lyrics_sha256'], expected_sha)
        self.assertEqual(rec['line_count'], 3)


class TestArrange(unittest.TestCase):
    def test_string_input_rejected(self):
        with self.assertRaises(TypeError):
            sf.arrange('shok jarurat')

    def test_object_in_list_rejected(self):
        with self.assertRaises(TypeError):
            sf.arrange([object()])

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            sf.arrange([])

    def test_valid(self):
        out = sf.arrange(['a', 'b'])
        self.assertEqual(out, '[Verse]\na\nb')


class TestEnsureWeeklySongJob(unittest.TestCase):
    def setUp(self):
        self.week_id = sf.weekly_song_id()
        self.valid_record = sf.canonical_lyrics_record(['line one', 'line two'], 'Title')

    def test_missing_lyrics(self):
        state = {'posts': [], 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state)
        self.assertEqual(res['status'], 'WAITING_FOR_LYRICS')
        self.assertEqual(state['posts'], [])
        self.assertEqual(state['generation_jobs'], [])

    def test_missing_containers_created(self):
        state = {}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CREATED')
        self.assertIn('posts', state)
        self.assertIn('generation_jobs', state)
        self.assertEqual(len(state['posts']), 1)
        self.assertEqual(len(state['generation_jobs']), 1)

    def test_malformed_state_posts_not_list(self):
        state = {'posts': 'important', 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(state['posts'], 'important')  # unchanged

    def test_malformed_record_invalid_sha(self):
        state = {'posts': [], 'generation_jobs': []}
        bad = dict(self.valid_record)
        bad['display_lyrics_sha256'] = 'deadbeef'
        res = sf.ensure_weekly_song_job(state, bad)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(state['posts'], [])

    def test_malformed_record_lines_not_list(self):
        state = {'posts': [], 'generation_jobs': []}
        bad = dict(self.valid_record)
        bad['lines'] = 'shok'
        res = sf.ensure_weekly_song_job(state, bad)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_existing_done_missing_lyrics_id(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'done'}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        # no mutation
        self.assertEqual(state['posts'][0]['generation_status'], 'done')

    def test_existing_done_uppercase_same_sha(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'DONE',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['posts'][0]['generation_status'], 'DONE')  # unchanged

    def test_duplicate_entries_divergent(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'queued',
                            'lyrics_id': 'a' * 64},
                           {'id': self.week_id, 'generation_status': 'done',
                            'lyrics_id': 'b' * 64}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(len(state['posts']), 2)

    def test_post_done_gen_blocked_diff_sha(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'done',
                            'lyrics_id': 'a' * 64}],
                 'generation_jobs': [{'id': self.week_id, 'generation_status': 'blocked',
                                      'lyrics_id': 'b' * 64}]}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_blocked_retry(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'blocked',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['posts'][0]['generation_status'], 'queued')
        # counterpart created
        self.assertEqual(len(state['generation_jobs']), 1)
        self.assertEqual(state['generation_jobs'][0]['generation_status'], 'queued')

    def test_only_one_container_entry(self):
        state = {'posts': [],
                 'generation_jobs': [{'id': self.week_id, 'generation_status': 'waiting',
                                      'lyrics_id': self.valid_record['display_lyrics_sha256']}]}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['generation_jobs'][0]['generation_status'], 'queued')
        self.assertEqual(len(state['posts']), 1)

    def test_unknown_status(self):
        state = {'posts': [{'id': self.week_id, 'generation_status': 'weird',
                            'lyrics_id': self.valid_record['display_lyrics_sha256']}],
                 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CONFLICT')

    def test_create_new(self):
        state = {'posts': [], 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, self.valid_record)
        self.assertEqual(res['status'], 'CREATED')
        self.assertEqual(len(state['posts']), 1)
        self.assertEqual(len(state['generation_jobs']), 1)


class TestSongProviderRoute(unittest.TestCase):
    def test_none_available(self):
        res = sf.song_provider_route(None)
        self.assertEqual(res['status'], 'wait')
        self.assertEqual(res['routes'], [])
        self.assertEqual(res['final_state'], 'WAITING_FOR_FREE_GPU')

    def test_malformed_available_non_dict(self):
        res = sf.song_provider_route('bad')
        self.assertEqual(res['status'], 'wait')

    def test_unknown_provider_truthy(self):
        res = sf.song_provider_route({'hf_official': 'yes'})
        self.assertEqual(res['status'], 'wait')
        self.assertEqual(res['routes'], [])

    def test_strict_true(self):
        res = sf.song_provider_route({'hf_official': True})
        self.assertEqual(res['status'], 'proceed')
        self.assertEqual(res['routes'], ['hf_official'])


class TestClassifySongFailure(unittest.TestCase):
    def test_limitless_creativity_not_quota(self):
        self.assertEqual(sf.classify_song_failure('limitless creativity'), 'blocked')

    def test_error_4290_not_quota(self):
        self.assertEqual(sf.classify_song_failure('error 4290'), 'blocked')

    def test_429_quota(self):
        self.assertEqual(sf.classify_song_failure('HTTP 429'), 'WAITING_FOR_FREE_QUOTA')

    def test_rate_limit(self):
        self.assertEqual(sf.classify_song_failure('rate limit exceeded'), 'WAITING_FOR_FREE_QUOTA')

    def test_gpu(self):
        self.assertEqual(sf.classify_song_failure('CUDA out of memory'), 'WAITING_FOR_FREE_GPU')

    def test_lyrics_missing(self):
        self.assertEqual(sf.classify_song_failure('lyrics missing'), 'WAITING_FOR_LYRICS')

    def test_lyrics_plural(self):
        self.assertEqual(sf.classify_song_failure('no lyrics provided'), 'WAITING_FOR_LYRICS')

    def test_non_string_inputs(self):
        self.assertEqual(sf.classify_song_failure(None, 123), 'blocked')
        self.assertEqual(sf.classify_song_failure(42, None), 'blocked')


class TestAcePayloadContract(unittest.TestCase):
    def valid_payload(self):
        return {
            'instrumental': False,
            'vocal_language': 'hi',
            'model': sf.ACE_MODEL,
            'bpm': 84,
            'duration': 60,
            'lyrics': '[Verse]\nline one\nline two',
            'chorus_repeat': False,
            'shift': 3.0,  # turbo documented shift (guarantee3)
        }

    def test_fn_index_rejected(self):
        payload = self.valid_payload()
        payload['fn_index'] = 77
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('fn_index' in p for p in problems))

    def test_unknown_key_rejected(self):
        payload = self.valid_payload()
        payload['evil'] = True
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('unknown keys' in p for p in problems))

    def test_long_lyrics_rejected(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\n' + 'x' * 50001
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('exceeds maximum length' in p for p in problems))

    def test_control_chars_rejected(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline\x00'
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('control characters' in p for p in problems))

    def test_newline_lyrics_allowed(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline one\nline two\nline three'
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_tab_lyrics_allowed(self):
        payload = self.valid_payload()
        payload['lyrics'] = '[Verse]\nline\tone'
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_real_payload_keys_pass(self):
        payload = {
            'instrumental': False,
            'vocal_language': 'hi',
            'model': sf.ACE_MODEL,
            'bpm': 84,
            'duration': 60,
            'lyrics': '[Verse]\nline one\nline two',
            'chorus_repeat': False,
            'thinking': True,
            'steps': 30,
            'batch_size': 4,
            'style': 'cinematic',
            'shift': 3.0,
        }
        self.assertEqual(sf.ace_payload_contract(payload), [])

    def test_invalid_optional_keys(self):
        payload = self.valid_payload()
        payload['thinking'] = 'yes'
        payload['steps'] = 0
        payload['batch_size'] = 100
        payload['style'] = ''
        payload['chorus_repeat'] = 'no'
        problems = sf.ace_payload_contract(payload)
        self.assertTrue(any('thinking' in p for p in problems))
        self.assertTrue(any('steps' in p for p in problems))
        self.assertTrue(any('batch_size' in p for p in problems))
        self.assertTrue(any('style' in p for p in problems))
        self.assertTrue(any('chorus_repeat' in p for p in problems))

    def test_valid_payload(self):
        self.assertEqual(sf.ace_payload_contract(self.valid_payload()), [])


class TestResolveAceFnIndex(unittest.TestCase):
    def test_cyclic_dict(self):
        cfg = {'a': {}}
        cfg['a']['self'] = cfg
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))

    def test_huge_config(self):
        # Build a deep chain exceeding depth limit
        cfg = {}
        cur = cfg
        for _ in range(200):
            cur['next'] = {}
            cur = cur['next']
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))

    def test_dependencies_api_name(self):
        cfg = {'dependencies': [{'api_name': 'other'}, {'api_name': 'generation_wrapper'}]}
        self.assertEqual(sf.resolve_ace_fn_index(cfg), 1)

    def test_direct_int(self):
        cfg = {'generation_wrapper': 5}
        self.assertEqual(sf.resolve_ace_fn_index(cfg), 5)

    def test_bool_rejected(self):
        cfg = {'generation_wrapper': True}
        self.assertIsNone(sf.resolve_ace_fn_index(cfg))



class TestAsalCallerShapes(unittest.TestCase):
    """Apply-lane sudhaar: asal persisted status / caller shape."""

    def setUp(self):
        self.week_id = sf.weekly_song_id()
        self.rec = sf.canonical_lyrics_record(['line one'], 'Title')
        self.sha = self.rec['display_lyrics_sha256']

    def _state(self, status):
        return {'posts': [{'id': self.week_id,
                           'generation_status': status,
                           'lyrics_id': self.sha}],
                'generation_jobs': [{'id': self.week_id,
                                     'generation_status': status,
                                     'lyrics_id': self.sha}]}

    def test_waiting_for_quota_exists_no_requeue(self):
        # WAITING_FOR_FREE_QUOTA asal persisted generation_status hai.
        for status in ('WAITING_FOR_FREE_QUOTA', 'WAITING_FOR_FREE_GPU',
                       'waiting_for_vocal_review', 'rendered'):
            state = self._state(status)
            res = sf.ensure_weekly_song_job(state, self.rec)
            self.assertEqual(res['status'], 'EXISTS', status)
            self.assertFalse(res['seeded'], status)
            self.assertEqual(state['posts'][0]['generation_status'],
                             status)

    def test_qa_failed_retry_queued(self):
        state = self._state('QA_FAILED')
        res = sf.ensure_weekly_song_job(state, self.rec)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertTrue(res['seeded'])
        self.assertEqual(state['posts'][0]['generation_status'], 'queued')

    def test_conflict_creates_no_containers(self):
        state = {'generation_jobs': [
            {'id': self.week_id, 'generation_status': 'queued',
             'lyrics_id': 'a' * 64},
            {'id': self.week_id, 'generation_status': 'done',
             'lyrics_id': 'b' * 64}]}
        res = sf.ensure_weekly_song_job(state, self.rec)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertNotIn('posts', state)

    def test_exists_creates_no_counterpart_container(self):
        state = {'posts': [{'id': self.week_id,
                            'generation_status': 'done',
                            'lyrics_id': self.sha}]}
        res = sf.ensure_weekly_song_job(state, self.rec)
        self.assertEqual(res['status'], 'EXISTS')
        self.assertNotIn('generation_jobs', state)

    def test_lyrics_id_mismatch_conflict(self):
        bad = dict(self.rec, lyrics_id='a' * 64)
        state = {'posts': [], 'generation_jobs': []}
        res = sf.ensure_weekly_song_job(state, bad)
        self.assertEqual(res['status'], 'CONFLICT')
        self.assertEqual(state['posts'], [])

    def test_section_blank_singing_ok(self):
        rec = sf.canonical_lyrics_record(
            ['[Verse]', 'abhi shok ke liye likhta hu'], 'T',
            singing_lines=['', 'custom singing'])
        self.assertEqual(rec['singing_source'], 'supplied')
        self.assertEqual(rec['lines'][1]['singing_text'],
                         'custom singing')

    def test_classify_limit_and_eligibility_words(self):
        self.assertEqual(sf.classify_song_failure('daily limit reached'),
                         'WAITING_FOR_FREE_QUOTA')
        self.assertEqual(sf.classify_song_failure('limitless creativity'),
                         'blocked')
        self.assertEqual(sf.classify_song_failure('eligibility pending'),
                         'PROVIDER_ELIGIBILITY_UNVERIFIED')
        self.assertEqual(sf.classify_song_failure('ZeroGPU busy'),
                         'WAITING_FOR_FREE_GPU')

    def test_route_junk_value_unverified(self):
        res = sf.song_provider_route({'hf_official': 'yes'})
        self.assertEqual(res['status'], 'wait')
        self.assertIn('hf_official', res['unverified'])

    def test_arrange_caps_and_control(self):
        with self.assertRaises(ValueError):
            sf.arrange(['x' * 2001])
        with self.assertRaises(ValueError):
            sf.arrange(['line\x00'])
        with self.assertRaises(TypeError):
            sf.arrange(b'shok')

class TestMirrorStatusDivergence(unittest.TestCase):
    """posts/generation_jobs mirror: ek blocked, dusri queued = retry;
    ek done = resurrect band (batch18 asal test_song_video se pakda)."""

    def _seeded(self):
        rec = sf.canonical_lyrics_record(
            ['abhi shok ke liye likhta hu', 'kabhi jarurat ban jayegi'], 'T')
        state = {'posts': [], 'generation_jobs': []}
        sf.ensure_weekly_song_job(state, rec)
        return state, rec

    def test_blocked_post_queued_job_retries(self):
        state, rec = self._seeded()
        state['posts'][0]['generation_status'] = 'blocked'
        res = sf.ensure_weekly_song_job(state, rec)
        self.assertTrue(res['seeded'])
        self.assertEqual(state['posts'][0]['generation_status'], 'queued')
        self.assertEqual(
            state['generation_jobs'][0]['generation_status'], 'queued')

    def test_done_post_blocked_job_no_resurrect(self):
        state, rec = self._seeded()
        state['posts'][0]['generation_status'] = 'done'
        state['generation_jobs'][0]['generation_status'] = 'blocked'
        res = sf.ensure_weekly_song_job(state, rec)
        self.assertFalse(res['seeded'])
        self.assertEqual(res['status'], 'EXISTS')
        self.assertEqual(state['posts'][0]['generation_status'], 'done')


if __name__ == '__main__':
    unittest.main()
