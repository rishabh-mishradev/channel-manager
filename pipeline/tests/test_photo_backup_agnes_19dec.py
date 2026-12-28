"""Photo backup route test (19 Dec 2026, Rishabh jad).

Jad: photo ke liye backup route hi nahi tha, Cloudflare quota
khatm hote hi run ruk gaya (run #54). Ab Agnes free no-card
backup route hai: Cloudflare fail/quota par system apne aap
Agnes par jayega, quality gate wahi rahega, proof gate
approved suchi se parkhega.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gen_images

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_agnes_route_wired():
    names = [n for n, _f in gen_images.ROUTES]
    assert names[:2] == ["cloudflare", "agnes"], names
    assert "agnes" in gen_images.PHOTO_QUALITY_ROUTES
    assert gen_images._KNOWN_ROUTE_FNS["agnes"] is gen_images.agnes
    assert gen_images._ROUTE_DEFAULTS["agnes"] == (736, 1312)
    assert ("agnes", "agnes-ai", "agnes-image-2.5-flash") in \
        gen_images.APPROVED_PHOTO_PROOFS
    assert ("cloudflare", "cloudflare-workers-ai",
            "flux-2-klein-4b") in gen_images.APPROVED_PHOTO_PROOFS


def test_agnes_key_missing_saaf_wajah():
    old = os.environ.pop("AGNES_API_KEY", None)
    try:
        try:
            gen_images.agnes("a real photo of a man in a market")
            raise AssertionError("key bina rukna chahiye tha")
        except gen_images._ConfigError as e:
            assert "AGNES_API_KEY" in str(e)
            assert "platform.agnes-ai.com" in str(e)
    finally:
        if old is not None:
            os.environ["AGNES_API_KEY"] = old


def test_gate_hardcode_hata():
    for rel in ("pipeline/reel_factory.py",
                "pipeline/nightly_run.py"):
        src = _read(rel)
        assert "APPROVED_PROVIDER_MODELS" in src, rel
    src = _read("pipeline/generation_jobs.py")
    # guarantee2-B: Pixabay rescue route gate mein juda
    assert '("cloudflare", "agnes", "pixabay")' in src
    yml = _read(".github/workflows/nightly.yml")
    assert yml.count("AGNES_API_KEY: ${{ secrets.AGNES_API_KEY }}") >= 3


if __name__ == "__main__":
    for _name, _fn in sorted(list(globals().items())):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("sab pass")
