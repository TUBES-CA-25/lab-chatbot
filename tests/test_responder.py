from app.services.responder import generate_response


def test_response_jadwal_contains_hours():
    resp = generate_response("jadwal", "jam buka")
    assert "07:00" in resp and "18:00" in resp


def test_response_aturan_sanksi_vs_syarat():
    assert generate_response("aturan", "apa sanksinya").startswith("Sanksi:")
    assert generate_response("aturan", "aturan lab").startswith("Aturan lab:")


def test_response_spesifikasi():
    resp = generate_response("spesifikasi", "spek pc")
    assert "40 PC" in resp and "Windows 10" in resp and "Python" in resp


def test_response_unknown_gives_suggestion():
    resp = generate_response(None, "abc")
    assert "tidak paham" in resp and "jadwal" in resp
