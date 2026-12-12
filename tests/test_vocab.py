from faultline.vocab import contains_banned_claim


def test_banned_tokens():
    assert contains_banned_claim("PASS — all clear")
    assert contains_banned_claim("Production-Ready build")
    assert contains_banned_claim('status": "PASS"')
    assert not contains_banned_claim("ready=false; refuse PASS theatre")
    assert not contains_banned_claim("never PASS — honesty rail")
    assert not contains_banned_claim("Matrix — never PASS.")
