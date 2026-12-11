#!/usr/bin/env python3
"""Giai CAPTCHA ALTCHA bang Python (chi dung cho test tu dong).

Widget ALTCHA tren trinh duyet tu giai proof-of-work trong nen, nhung
o moi truong headless no khong tu giai (can click / worker bi han che)
nen test lay payload bang cach giai truc tiep o day roi chen vao widget
(`w.value = payload`) truoc khi submit form — luong gui captcha + backend
chap nhan van duoc kiem chung day du.

Dung: python3 solve-captcha.py [api_base]
In ra 1 dong: payload base64 cua loi giai (hoac loi -> exit 1).
"""
import json
import sys
import urllib.request

API_BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8000'


def main():
    from altcha import Challenge, ChallengeParameters, Payload, solve_challenge

    with urllib.request.urlopen(API_BASE + '/auth/captcha-challenge', timeout=10) as r:
        ch = json.loads(r.read())
    p = ch['parameters']
    cp = ChallengeParameters(
        algorithm=p['algorithm'], cost=p['cost'], key_length=p['keyLength'],
        key_prefix=p.get('keyPrefix'), nonce=p['nonce'], salt=p['salt'],
        expires_at=p['expiresAt'])
    c = Challenge(parameters=cp, signature=ch['signature'])
    sol = solve_challenge(c)
    print(Payload(challenge=c, solution=sol).to_base64())


if __name__ == '__main__':
    main()
