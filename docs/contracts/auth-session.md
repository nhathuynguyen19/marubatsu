# Auth / session contract (stage 0)
Access token 60 minutes; refresh token rotates with previous
generations retained for a 5-minute grace window. Multi-tab refresh
with the same old token must not log a valid session out. Logout
revokes refresh and invalidates current-user cache. Locked/deleted
accounts are blocked with old tokens. Logs never contain token values.
