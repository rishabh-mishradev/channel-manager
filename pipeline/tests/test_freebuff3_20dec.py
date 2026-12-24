"""Freebuff teesra report daave — C48: grep se vyavhaar test.

Pehle source substring tha; ab asal function chalakar parkha jata hai.
Quota-gate/placeholder-poster wiring daave bade teston mein hain
(test_quota_ledger_17dec, test_hissaB_24dec), yahan dohraaye nahi.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import model_health
import model_preflight
import vision_models

pair = vision_models.gemini_review_models({})
assert len(pair) == 2 and all(pair), pair
# preflight/health wahi jodi istemal karte hain, alag hardcode nahi.
assert model_preflight.gemini_review_models({}) == pair
assert model_health.gemini_review_models({}) == pair
# gemini-lite route asal registry mein review model se juda hai.
routes = vision_models.active_vision_routes({}, [])
assert "gemini-lite" in routes, routes
# lite model env se badle toh jodi ka dusra hissa wahi deta hai.
assert vision_models.gemini_review_models(
    {"GEMINI_LITE_MODEL": "lite-x"})[1] == "lite-x"
print("SAB PASS")
