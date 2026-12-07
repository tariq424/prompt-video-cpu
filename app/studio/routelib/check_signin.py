"""Is this route's own profile signed in?  python -m studio.routelib.check_signin <site>
Prints one JSON line {"site", "state", "evidence"}; state is signed_in, login_wall, unknown or error. Opens the profile
parked off-screen (the routes' own launcher), reads the home page, closes it. Nothing is typed or clicked."""
import json
import sys

from . import routes as R


def main():
    site = sys.argv[1]
    pw = ctx = None
    try:
        pw, ctx, page, _ = R._browser(site)
        R._goto(page, R.HOME_URLS[site])
        page.wait_for_timeout(3000)
        state, evidence = R._signin_state(page, site)
    except Exception as e:
        state, evidence = "error", f"{type(e).__name__}: {' '.join(str(e).split())[:200]}"
    finally:
        try:
            if ctx: ctx.close()
            if pw: pw.stop()
        except Exception:
            pass
    print(json.dumps({"site": site, "state": state, "evidence": evidence}), flush=True)


if __name__ == "__main__":
    main()
