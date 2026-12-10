"""ชุดข้อสอบซิงก์: ซิงก์เพลงที่แก้มือจนตรงแล้ว (เข้ารหัสใน sync-jobs/bench/) แล้วเทียบกับเวลาที่ถูก
usage: SNS_SYNC_KEY=... python ci/bench.py bench/b01.bin out.json   → เขียนแค่ตัวเลขคะแนน ไม่มีเนื้อเพลง"""
import os, sys, json, time, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cloud_sync as CS


def score(res, truth):
    S = res["S"]; T = truth["T"]; n = min(len(S), len(T))
    e = [abs(S[i] - T[i]) for i in range(n)]
    we = []
    for i, q in enumerate((res.get("fa") or [])[:n]):
        U = q.get("units") or []; W = truth["W"][i] if i < len(truth["W"]) else []
        if len(U) == len(W):
            we += [abs(u[2] - w) for u, w in zip(U, W) if u[2] is not None]
    pct = lambda xs, th: round(100 * sum(1 for x in xs if x <= th) / max(1, len(xs)), 1)
    return {"lines": n, "med": round(statistics.median(e), 3) if e else None, "le03": pct(e, .3), "le06": pct(e, .6),
            "worst": round(max(e), 2) if e else None, "bad": [i + 1 for i in range(n) if e[i] > 1.0],
            "words": len(we), "wmed": round(statistics.median(we), 3) if we else None, "wle03": pct(we, .3),
            "repeats": [[r["a"] + 1, r["b"] + 1, r["t"]] for r in res.get("repeats", [])],
            "e_walk": [round(S[i] - T[i], 2) for i in range(n)],
            "e_fa": [round(res["S_fa"][i] - T[i], 2) for i in range(n)] if res.get("S_fa") else None,
            "conf_fa": res.get("conf_fa"), "wfrac": res.get("wfrac")}


def main():
    f, out = sys.argv[1], os.path.abspath(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else "walk"
    _, meta, audio = CS.open_job(CS.keys(), open(f, "rb").read())
    truth = meta.pop("bench"); t0 = time.time()
    if mode == "fa": meta["walk"] = False
    if mode == "walk2": meta["walkv"] = 2
    if mode.startswith("walk"): meta["walk"] = True
    try:
        r = score(CS.run(meta, audio), truth); r["ok"] = True
    except Exception as e:
        r = {"ok": False, "err": str(e)[:200]}
    r["id"] = truth["id"]; r["mode"] = mode; r["secs"] = round(time.time() - t0)
    json.dump(r, open(out, "w")); print(json.dumps(r))


if __name__ == "__main__":
    main()
