"""Run directly with Python -I. No emulator, ADB, real profile or player data."""
import os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
from urllib.request import urlopen


def run():
    project = Path(__file__).resolve().parent
    candidates = [os.environ.get("CHROME"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                  "/usr/bin/chromium", "/usr/bin/google-chrome"]
    chrome = next((c for c in candidates if c and Path(c).is_file()), None)
    if not chrome:
        print("SKIP: Set CHROME to the path of Chrome or Edge.")
        return
    chrome = str(Path(chrome).resolve())
    with tempfile.TemporaryDirectory(prefix="pilot-qa-") as tmp:
        root = Path(tmp)
        for name in ("server", "settings", "farm", "session_state", "roster", "routine", "routine_planner", "event_guides"):
            shutil.copyfile(project/(name+".py"), root/(name+".py"))
        (root/"web").mkdir()
        for filename in ("index.html", "app.js", "orbit.svg", "style.css"):
            shutil.copyfile(project/"web"/filename,root/"web"/filename)
        sys.path.insert(0, str(root))
        import server
        if server.ROOT != root or server.LOCAL != root/"local":
            raise RuntimeError("Refusing to run outside the temporary copy")
        roster = server.Roster(server.LOCAL)
        roster.add("qa", "sample", "single", "archer", 60, 80, 12, False)
        sent = []
        command = server.command
        def guarded(body):
            action = body.get("action")
            if action not in {"save", "recommend", "rename", "catalog", "preview", "routine_save", "guide_preview", "guide_update"}:
                raise ValueError("no game input")
            sent.append(action)
            return command(body)
        server.command = guarded
        with (root/"web"/"app.js").open("a", encoding="utf8") as js:
            js.write(r"""
    ;(async()=>{
      const check=(ok,name)=>{if(!ok) throw new Error(name)};
      const violations=[];
      addEventListener("securitypolicyviolation", e=>violations.push(e.violatedDirective));
      try {
        for(let i=0;i<50&&!online;i++) await new Promise(r=>setTimeout(r,100));
        check(online&&!readOnly()&&state.roster.length===1,"state");
        check(getComputedStyle(document.querySelector("aside")).position==="fixed","css");
        const img=new Image();
        img.src="/orbit.svg";
        await img.decode();
        document.querySelector("[value=farm]").click();
        byField("quest").value="fake quest";
        byField("quest").dispatchEvent(new Event("input"));
        check(dirty&&!validate(),"form");
        document.querySelector("[data-command=save]").click();
        for(let i=0;i<50&&state.config.quest!=="fake quest";i++) await new Promise(r=>setTimeout(r,100));
        check(!dirty&&state.config.quest==="fake quest","save");
        editUnit(state.roster[0]);
        for(const [key,value] of Object.entries({name:"test",role:"aoe",class_name:"saber",cost:"16"}))
          $("editForm").elements[key].value=value;
        $("editForm").requestSubmit();
        for(let i=0;i<50&&state.roster[0].cost!==16;i++) await new Promise(r=>setTimeout(r,100));
        check(state.roster[0].cost===16&&state.roster[0].name==="test","rename");
        document.querySelector("[data-command=recommend]").click();
        for(let i=0;i<50&&$("recommended").hidden;i++) await new Promise(r=>setTimeout(r,100));
        check($("recommended").textContent.includes("test"),"recommend");
        draft.train_ids=["qa"];
        controls();
        check(document.querySelector("[data-command=train]").disabled,"train gate");
        while(pending)await new Promise(r=>setTimeout(r,80));
        await loadCatalog();
        check($("resources").options.length>1,"resource catalog");
        field("kind").value="resource";
        field("resource").value="QP";
        field("runs").value=2;
        field("limit").value=3;
        field("daily").checked=true;
        await batchAction("preview");
        check(batchProof&&$("planList").textContent.includes("宝物库"),"batch preview");
        await batchAction("routine_save");
        check(state.routine.runs===2&&state.routine.daily,"batch profile");
        $("guideExample").click();
        await batchAction("guide_preview");
        check($("guideReview").textContent.includes("已结束"),"closed event");
        await batchAction("guide_update");
        check(field("event").value==="demo-cn"&&!batchProof,"guide update");
        check(!violations.length,"CSP");
        document.body.dataset.integration="passed";
      } catch(e){document.body.dataset.integration=String(e)}
    })();
    """)
        with server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler) as service:
            threading.Thread(target=service.serve_forever,daemon=True).start()
            url="http://127.0.0.1:%d/" % service.server_port
            try:
                with urlopen(url,timeout=4) as resp:
                    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
                    assert resp.headers["Cache-Control"]=="no-store"
                html=subprocess.check_output([chrome,"--headless=new","--disable-gpu",
                    "--disable-sync","--disable-background-networking","--no-first-run",
                    "--user-data-dir="+str(root/"browser"),"--window-size=1280,900",
                    "--virtual-time-budget=3000","--dump-dom",url],timeout=30,
                    stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                assert b'data-integration="passed"' in html,html.split(b"<body")[1][:140]
                assert sent==["save","rename","recommend","catalog","preview","routine_save","guide_preview","guide_update"],sent
                assert server.settings.load()["quest"]=="fake quest"
                print("PASS: local HTTP / CSP / profile / planner / event updates")
            finally:
                service.shutdown()


if __name__ == "__main__":
    run()

