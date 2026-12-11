"""Decentralized unstructured P2P peer (TCP + JSON, flooding with TTL).
Usage: python peer.py config_P1.json"""
import socket, threading, json, sqlite3, time, uuid, os, sys, hashlib

cfg = json.load(open(sys.argv[1]))
ID, IP, PORT = cfg["id"], cfg["ip"], cfg["port"]
DISCOVER = cfg.get("discover", False)             # merge neighbors' PEER_LIST ?
peers = {k: tuple(v) for k, v in cfg["neighbors"].items()}   # known neighbors
alive = {k: True for k in peers}                  # neighbor status (STATUS check)
seen, results, last = set(), {}, []               # processed request ids / answers
parallel = False                                  # sequential or threaded flooding
lock = threading.Lock()
os.makedirs(f"share_{ID}", exist_ok=True)         # files this peer shares
os.makedirs(f"down_{ID}", exist_ok=True)          # downloaded files
db = sqlite3.connect(f"{ID}.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS res(id TEXT PRIMARY KEY, title TEXT, "
           "category TEXT, filename TEXT, owner_id TEXT)")


def send(addr, msg, reply=False):
    """Send one JSON message over a new TCP connection; optionally read a JSON reply."""
    try:
        with socket.create_connection(addr, timeout=2) as s:
            s.sendall((json.dumps(msg) + "\n").encode())
            if reply:
                return json.loads(s.makefile("rb").readline())
        return True
    except Exception:
        return None


def register(title, category, filename):
    """REGISTER: store resource metadata in the LOCAL repository only."""
    with lock:
        n = db.execute("SELECT COUNT(*) FROM res").fetchone()[0] + 101
        db.execute("INSERT INTO res VALUES (?,?,?,?,?)", (f"{ID}-R{n}", title, category, filename, ID))
        db.commit()


def search_local(kw):
    """Search the local repository (title or category contains the keyword)."""
    with lock:
        rows = db.execute("SELECT id,title,category,filename FROM res WHERE title LIKE ? OR category LIKE ?",
                          (f"%{kw}%",) * 2).fetchall()
    return [{"id": r[0], "title": r[1], "category": r[2], "filename": r[3],
             "owner_id": ID, "owner_ip": IP, "owner_port": PORT} for r in rows]


def targets(exclude):
    """Alive neighbors to which a request can be forwarded (except the sender)."""
    return [a for k, a in peers.items() if alive.get(k) and k != exclude]


def forward(msg, tg):
    """Flooding step: send msg to every target, sequentially or in parallel threads."""
    if parallel:
        ts = [threading.Thread(target=send, args=(a, msg)) for a in tg]
        [t.start() for t in ts]
        [t.join() for t in ts]
    else:
        for a in tg:
            send(a, msg)


def handle(conn):
    """Process one incoming message according to its 'operation' field."""
    with conn:
        try:
            m = json.loads(conn.makefile("rb").readline())
            op = m["operation"]
        except Exception:
            return
        if op == "SEARCH":
            with lock:                                   # duplicate detection
                if m["request_id"] in seen:
                    return
                seen.add(m["request_id"])
            m["ttl"] -= 1
            tg = targets(m["from"]) if m["ttl"] > 0 else []
            send((m["origin_ip"], m["origin_port"]),     # answer DIRECTLY to the origin
                 {"operation": "SEARCH_RESULT", "request_id": m["request_id"], "peer_id": ID,
                  "resources": search_local(m["keyword"]), "sent": len(tg)})
            m["from"] = ID
            forward(m, tg)                               # flood to the other neighbors
        elif op == "SEARCH_RESULT":
            results.setdefault(m["request_id"], []).append((time.time(), m))
        elif op == "GET":
            with lock:
                r = db.execute("SELECT filename FROM res WHERE id=?", (m["resource_id"],)).fetchone()
            path = r and os.path.join(f"share_{ID}", r[0])
            if not path or not os.path.exists(path):
                conn.sendall(b'{"status": "ERROR"}\n')
                return
            data = open(path, "rb").read()
            hdr = {"status": "OK", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            conn.sendall(json.dumps(hdr).encode() + b"\n" + data)
        elif op in ("JOIN", "PEER_LIST"):
            if op == "JOIN":                             # the joining peer becomes a neighbor
                peers[m["peer_id"]], alive[m["peer_id"]] = (m["ip"], m["port"]), True
            known = {k: list(v) for k, v in peers.items()}
            known[ID] = [IP, PORT]
            conn.sendall((json.dumps({"operation": "PEER_LIST", "peers": known}) + "\n").encode())
        elif op == "STATUS":
            conn.sendall(b'{"status": "OK"}\n')


def server():
    """Listen on the TCP port; one thread per incoming connection."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT))
    s.listen(20)
    while True:
        c, _ = s.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()


def join():
    """JOIN: announce ourselves to the configured neighbors (and learn new peers)."""
    for k, a in list(peers.items()):
        r = send(a, {"operation": "JOIN", "peer_id": ID, "ip": IP, "port": PORT}, True)
        if r and DISCOVER:
            for p, ad in r["peers"].items():
                if p != ID and p not in peers:
                    peers[p], alive[p] = tuple(ad), True
                    send(tuple(ad), {"operation": "JOIN", "peer_id": ID, "ip": IP, "port": PORT})


def monitor():
    """STATUS: every 10 s check the neighbors and update their state (UP/DOWN)."""
    while True:
        for k, a in list(peers.items()):
            alive[k] = bool(send(a, {"operation": "STATUS"}, True))
        time.sleep(10)


def search(kw, ttl):
    """Start a flooding search, wait for answers, print results and statistics."""
    global last
    rid = uuid.uuid4().hex[:8]
    seen.add(rid)
    results[rid] = []
    msg = {"operation": "SEARCH", "keyword": kw, "request_id": rid, "origin_id": ID,
           "origin_ip": IP, "origin_port": PORT, "ttl": ttl, "from": ID}
    t0 = time.time()
    tg = targets(None) if ttl > 0 else []
    forward(msg, tg)
    t_fwd = time.time() - t0                              # time spent forwarding
    time.sleep(2)                                         # wait for SEARCH_RESULT messages
    rs = results[rid]
    last = search_local(kw) + [r for _, m in rs for r in m["resources"]]
    for i, r in enumerate(last):
        print(f"[{i}] {r['title']} ({r['filename']}) @ {r['owner_id']} {r['owner_ip']}:{r['owner_port']}")
    t_resp = max([t for t, _ in rs], default=t0) - t0     # arrival of the last answer
    print(f"peers reached={len(rs)} | messages={len(tg) + sum(m['sent'] for _, m in rs)} | "
          f"resources={len(last)} | forward time={t_fwd:.4f}s | last response={t_resp:.4f}s "
          f"| mode={'parallel' if parallel else 'sequential'}")


def download(r):
    """GET: ask the owner directly for the file, save it and verify its SHA-256."""
    try:
        with socket.create_connection((r["owner_ip"], r["owner_port"]), timeout=5) as s:
            s.sendall((json.dumps({"operation": "GET", "resource_id": r["id"]}) + "\n").encode())
            f = s.makefile("rb")
            h = json.loads(f.readline())
            if h["status"] != "OK":
                print("Resource not found on the owner")
                return
            data = f.read(h["size"])
        open(f"down_{ID}/{r['filename']}", "wb").write(data)
        print("Downloaded, integrity", "OK" if hashlib.sha256(data).hexdigest() == h["sha256"] else "FAILED")
    except Exception as e:
        print("Download error:", e)


if __name__ == "__main__":
    threading.Thread(target=server, daemon=True).start()
    join()
    threading.Thread(target=monitor, daemon=True).start()
    print(f"Peer {ID} listening on {IP}:{PORT}")
    while True:
        c = input("\n1.Register 2.List 3.Neighbors 4.Search 5.Download "
                  "6.Parallel on/off 7.Delete 8.Update 0.Quit > ").strip()
        if c == "1":
            register(input("title: "), input("category: "), input(f"filename (inside share_{ID}/): "))
        elif c == "2":                                    # LIST
            for r in db.execute("SELECT * FROM res"):
                print(r)
        elif c == "3":
            for k, a in peers.items():
                print(k, a, "UP" if alive.get(k) else "DOWN")
        elif c == "4":
            search(input("keyword: "), int(input("ttl: ")))
        elif c == "5":
            download(last[int(input("result number: "))])
        elif c == "6":
            parallel = not parallel
            print("parallel =", parallel)
        elif c == "7":
            db.execute("DELETE FROM res WHERE id=?", (input("resource id: "),))
            db.commit()
        elif c == "8":
            db.execute("UPDATE res SET title=? WHERE id=?", (input("new title: "), input("resource id: ")))
            db.commit()
        elif c == "0":
            break
