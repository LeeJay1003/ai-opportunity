import tempfile
from pathlib import Path
import server

def run():
    with tempfile.TemporaryDirectory() as folder:
        server.DB=Path(folder)/"test.sqlite"
        app=server.app
        app.config.update(TESTING=True,SECRET_KEY="isolated-only-"+"x"*32,SESSION_COOKIE_SECURE=False)
        h={"X-Desk-Request":"1"}
        lookup=server.directory()
        org=next(iter(lookup))
        grid=lookup[org][0]
        base={"org":org,"grid":"","phone":"10000000000","password":"isolated password"}
        with app.app_context():
            server.db().executescript(server.SCHEMA)
            server.new_account(dict(base,username="manager",name="管理员"),"admin")
            server.new_account(dict(base,username="old-engineer",name="原支撑人员",team="支撑组"),"support")
        admin,req,support,other=[app.test_client() for _ in range(4)]
        def post(c,p,d,code=200):
            r=c.post("/api/"+p,json=d,headers=h)
            assert r.status_code==code,(p,r.status_code,r.get_json())
            return r.get_json()
        def log(c,name,pw=base["password"]):
            return post(c,"login",dict(username=name,password=pw))
        assert req.get("/api/tickets").status_code==401
        assert req.get("/api/bootstrap").get_json()["current"] is None
        assert sum(map(len,lookup.values()))==78
        post(req,"register",dict(base,username="requester",name="需求人",role="admin"))
        assert log(req,"requester")["role"]=="requester"
        assert req.get("/api/accounts").status_code==403
        post(other,"register",dict(base,username="other-user",name="其他需求人"))
        log(other,"other-user")
        log(admin,"manager")
        post(admin,"accounts",dict(base,username="engineer",name="支撑人",team="支撑中心",role="support"),403)
        post(support,"login",{"username":"old-engineer","password":base["password"]},401)
        assert support.get("/api/tickets").status_code==401
        assert "phone" not in req.get("/api/people").get_json()[0]
        profile=dict(name="支撑人",team="支撑组",phone="10000000000",skills=["AI培训"],products=["自定义产品"],bio="",active=True)
        post(req,"people/new",profile,403)
        post(admin,"people/new",profile)
        person=next(p for p in admin.get("/api/people").get_json() if p["name"]=="支撑人")
        post(admin,"people/"+person["id"],{**profile,"bio":"可做演示"})
        payload=dict(org=org,grid=grid,client="样例单位",cat="AI培训",products=["自定义产品"],time="2026-12-09T13:00",end="2026-12-09T15:00",
                     mode="现场",location="示例地址",people="示例部门",detail="演示",goal="试点",flex="可协调",priority="普通",preferred="")
        ident=post(req,"tickets",payload)["id"]
        first=req.get("/api/bootstrap").get_json()
        assert first["current"]["role"]=="requester" and not first["tickets_loaded"] and first["tickets"]==[]
        own=req.get("/api/bootstrap?view=mine").get_json()
        assert own["tickets_loaded"] and own["tickets"][0]["id"]==ident and own["accounts"]==[]
        assert other.get("/api/tickets").get_json()==[]
        assert support.get("/api/tickets").status_code==401
        url="tickets/"+ident+"/action"
        post(other,url,{"action":"accept","revision":1},404)
        post(req,url,{"action":"assign","revision":1},403)
        post(admin,url,dict(payload,action="assign",person=person["id"],arrangement="演示支撑",revision=1))
        assert req.get("/api/tickets").get_json()[0]["status"]=="已安排"
        post(support,url,{"action":"accept","revision":2},401)
        post(admin,url,{"action":"accept","revision":2},403)
        post(req,url,{"action":"complete","revision":2},403)
        assert req.get("/api/tickets").get_json()[0]["assignment"]["phone"]=="10000000000"
        post(admin,url,{"action":"complete","revision":2,"visit_date":"2026-12-09","result":"完成演示","next":"无","owner":"无"})
        assert req.get("/api/tickets").get_json()[0]["status"]=="已完成"
        assert "completion" not in req.get("/api/tickets").get_json()[0]
        assert admin.get("/api/tickets").get_json()[0]["completion"]["visit_date"]=="2026-12-09"
        req_id=req.get("/api/me").get_json()["id"]
        post(admin,"accounts/"+req_id+"/reset",{"password":"temporary reset password"})
        assert req.get("/api/me").status_code==401
        assert log(req,"requester","temporary reset password")["must_change"]
        assert req.get("/api/tickets").status_code==403
        admin_id=post(admin,"tickets",{**payload,"client":"管理员发起的需求"})["id"]
        admin_tickets=admin.get("/api/tickets").get_json()
        assert {t["id"] for t in admin_tickets}=={ident,admin_id}
        assert [t["id"] for t in admin_tickets if t["is_mine"]]==[admin_id]
        post(admin,"tickets/"+admin_id+"/action",{"action":"supplement","revision":1,"reason":"补充会议信息"})
        post(admin,"tickets/"+admin_id+"/action",{"action":"respond","revision":2,"extra":"已确认会议室"})
        assert next(t for t in admin.get("/api/tickets").get_json() if t["id"]==admin_id)["status"]=="待调度"
        server.platform_identity=lambda: {"id":100,"username":"city-other","display_name":"市公司另一管理员","role":"city",
                                          "organization_name":"综合管理","grid_name":None}
        assert app.test_client().get("/api/me").get_json()["role"]=="admin"
        server.platform_identity=None
        assert admin.get("/").status_code==200
        print("PASS: grids, city authority, no staff login or acceptance, direct assignment, internal visit notes, requester password reset.")

if __name__=="__main__":
    run()
