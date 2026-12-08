"""Read-only HTTP checks, except for normal on-demand linked-profile creation."""
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app as platform


def get(base, path, cookie=None, embedded=False):
    headers = {"Cookie": f"session={cookie}"} if cookie else {}
    if embedded:
        headers["X-Desk-Platform"] = "1"
    with urlopen(Request(base+path, headers=headers),timeout=10) as r:
        return r.read().decode()


def main(base):
    parent=platform.app
    with parent.app_context():
        db=platform.get_db()
        standalone=get(base,"/support/")
        assert "政企AI支撑协同工作台" in standalone and 'data-view="inbox"' not in standalone
        script=get(base,"/support/app.js")
        assert "bootstrap?view=" in script and "记录拜访反馈" in script and "accept-form" not in script
        assert ".desk-region" in get(base,"/support/embedded.css")
        directory=json.loads(get(base,"/support/api/directory"))
        expected=db.execute("""SELECT COUNT(*) FROM grids g JOIN organizations o ON o.id=g.organization_id
          WHERE g.active=1 AND o.code!='city'""").fetchone()[0]
        assert directory and sum(map(len,directory.values()))==expected
        try:
            get(base,"/support/api/tickets")
            raise AssertionError("Anonymous tickets unexpectedly available")
        except HTTPError as e:
            assert e.code==401
        serializer=parent.session_interface.get_signing_serializer(parent)
        for predicate,role in (("username='admin' AND role='city'","admin"),("role='branch'","requester")):
            user=db.execute(f"SELECT id FROM users WHERE {predicate} AND active=1 AND must_change_password=0 ORDER BY id LIMIT 1").fetchone()
            if not user and role=="requester":
                continue
            assert user, "No active principal admin"
            cookie=serializer.dumps({"user_id":user["id"]})
            who=json.loads(get(base,"/support/api/me",cookie))
            assert who["role"]==role and who["linked"]
            overview=get(base,"/opportunities",cookie)
            nav=overview.split('<nav class="dashboard-topnav"',1)[1].split("</nav>",1)[0]
            assert nav.index("首页")<nav.index("支撑协同")<nav.index("商机台账")
            embedded=get(base,"/support-workbench",cookie)
            assert embedded.count('<header class="topbar">')==1 and 'id="support-workbench"' in embedded
            assert "使用独立支撑账号" not in embedded
            assert "admin:['dispatch','apply','mine'" in script
            assert '<aside class="rail">' not in embedded and 'href="/support-workbench">支撑协同' in embedded
            boot=json.loads(get(base,"/support/api/bootstrap",cookie,True))
            assert boot["current"]["role"]==role and boot["current"]["linked"]
            assert sum(map(len,boot["directory"].values()))==expected and boot["accounts"]==[]
            if role=="requester":
                assert not boot["tickets_loaded"] and boot["tickets"]==[]
            assert isinstance(json.loads(get(base,"/support/api/tickets",cookie)),list)
            try:
                accounts=json.loads(get(base,"/support/api/accounts",cookie))
                assert role=="admin" and accounts
            except HTTPError as e:
                assert role=="requester" and e.code==403
        print(f"PASS support desk: linked login, admin/requester access, authenticated navigation, {expected} active grids")


if __name__=="__main__":
    main(sys.argv[1])
