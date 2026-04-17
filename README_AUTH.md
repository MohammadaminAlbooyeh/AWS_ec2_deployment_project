Authentication notes — refresh token cookie-only

- Refresh tokens are now stored and transported only via a Secure, HttpOnly cookie named `refresh_token`.
- The API will not accept `refresh_token` in the request body anymore; calls to `POST /refresh` must include the cookie.

Recommended flows (examples use `curl` storing cookies in `cookies.txt`):

- Login (sets cookie):
```bash
curl -c cookies.txt -X POST http://localhost:8000/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=alice&password=secret"
```

- Use access token (returned in JSON) for authenticated requests:
```bash
curl -H "Authorization: Bearer <ACCESS_TOKEN>" http://localhost:8000/users/me
```

- Refresh (uses HttpOnly cookie, cookie will be rotated by the server):
```bash
curl -b cookies.txt -c cookies.txt -X POST http://localhost:8000/refresh
```

- Logout (revokes token server-side and clears cookie):
```bash
curl -b cookies.txt -c cookies.txt -X POST http://localhost:8000/logout
```

Notes and best practices:
- Use HTTPS in production; cookies are set with `secure=True` so local non-HTTPS testing may require changing that flag.
- Keep `ACCESS_TOKEN` short-lived and store it in memory on the client; avoid persistent storage for access tokens.
- HttpOnly cookies cannot be read by JavaScript; to refresh automatically, the client should call `/refresh` when access token is about to expire (send request which includes cookie automatically).
