"""GUI لـ peer.py (دون تعديل peer.py).
الاستعمال:  python gui.py config_P1.json
(ضع gui.py في نفس مجلد peer.py، وشغّله من نفس المجلد الذي تشغّل منه peer.py عادةً)"""
import sys, os, threading, queue, shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# --- اختيار ملف الإعداد إذا لم يُمرَّر في سطر الأوامر ---
if len(sys.argv) < 2:
    _r = tk.Tk(); _r.withdraw()
    _p = filedialog.askopenfilename(title="اختر ملف الإعداد (config)",
                                    filetypes=[("JSON", "*.json")])
    _r.destroy()
    if not _p:
        sys.exit(0)
    sys.argv.append(_p)

import peer  # نفس الكود الأصلي، يقرأ sys.argv[1] كالعادة

# --- التقاط ما تطبعه دوال peer.py (print) وعرضه في السجل ---
logq = queue.Queue()


class Writer:
    def write(self, s):
        if s.strip():
            logq.put(s.rstrip())

    def flush(self):
        pass


sys.stdout = Writer()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Peer {peer.ID} — {peer.IP}:{peer.PORT}")
        self.geometry("900x560")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tab_res, self.tab_nb, self.tab_se = (ttk.Frame(nb) for _ in range(3))
        nb.add(self.tab_res, text=" (Register / List)")
        nb.add(self.tab_se, text="  (Search / Download)")
        nb.add(self.tab_nb, text=" (Neighbors)")
        self.build_resources()
        self.build_search()
        self.build_neighbors()

        # سجل الرسائل
        lf = ttk.LabelFrame(self, text="Log")
        lf.pack(fill="x", padx=6, pady=(0, 6))
        self.log = tk.Text(lf, height=7, state="disabled")
        self.log.pack(fill="x")

        self.after(100, self.poll_log)
        self.after(1000, self.refresh_neighbors)
        self.refresh_resources()
        self.start_peer()

    # ---------- تشغيل الـ peer (نفس ترتيب main الأصلي) ----------
    def start_peer(self):
        threading.Thread(target=peer.server, daemon=True).start()

        def boot():
            peer.join()
            threading.Thread(target=peer.monitor, daemon=True).start()
        threading.Thread(target=boot, daemon=True).start()
        print(f"Peer {peer.ID} listening on {peer.IP}:{peer.PORT}")

    # ---------- تبويب الموارد ----------
    def build_resources(self):
        f = self.tab_res
        form = ttk.Frame(f); form.pack(fill="x", padx=6, pady=6)
        self.e_title, self.e_cat, self.e_file = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for i, (lbl, var) in enumerate([("Title", self.e_title), ("Category", self.e_cat),
                                        (f"Filename (share_{peer.ID}/)", self.e_file)]):
            ttk.Label(form, text=lbl).grid(row=0, column=2 * i, padx=3)
            ttk.Entry(form, textvariable=var, width=18).grid(row=0, column=2 * i + 1, padx=3)
        ttk.Button(form, text="استعراض...", command=self.browse).grid(row=0, column=6, padx=3)
        ttk.Button(form, text="Register", command=self.do_register).grid(row=0, column=7, padx=3)

        cols = ("id", "title", "category", "filename", "owner")
        self.tv_res = ttk.Treeview(f, columns=cols, show="headings", height=12)
        for c in cols:
            self.tv_res.heading(c, text=c); self.tv_res.column(c, width=140)
        self.tv_res.pack(fill="both", expand=True, padx=6)
        bar = ttk.Frame(f); bar.pack(fill="x", padx=6, pady=6)
        ttk.Button(bar, text="List / تحديث", command=self.refresh_resources).pack(side="left", padx=3)
        ttk.Button(bar, text="Update title", command=self.do_update).pack(side="left", padx=3)
        ttk.Button(bar, text="Delete", command=self.do_delete).pack(side="left", padx=3)

    def browse(self):
        p = filedialog.askopenfilename(title="اختر ملفاً للمشاركة")
        if not p:
            return
        share = os.path.abspath(f"share_{peer.ID}")
        if os.path.dirname(os.path.abspath(p)) != share:   # انسخه إلى مجلد المشاركة
            shutil.copy(p, share)
        self.e_file.set(os.path.basename(p))
        if not self.e_title.get():
            self.e_title.set(os.path.splitext(os.path.basename(p))[0])

    def do_register(self):
        if not (self.e_title.get() and self.e_file.get()):
            return messagebox.showwarning("تنبيه", "أدخل العنوان واسم الملف")
        peer.register(self.e_title.get(), self.e_cat.get(), self.e_file.get())
        self.e_title.set(""); self.e_cat.set(""); self.e_file.set("")
        self.refresh_resources()

    def refresh_resources(self):
        self.tv_res.delete(*self.tv_res.get_children())
        for r in peer.db.execute("SELECT * FROM res"):
            self.tv_res.insert("", "end", values=r)

    def selected_res_id(self):
        s = self.tv_res.selection()
        if not s:
            messagebox.showinfo("تنبيه", "اختر موردا من الجدول")
            return None
        return self.tv_res.item(s[0])["values"][0]

    def do_delete(self):
        rid = self.selected_res_id()
        if rid:
            peer.db.execute("DELETE FROM res WHERE id=?", (rid,)); peer.db.commit()
            self.refresh_resources()

    def do_update(self):
        rid = self.selected_res_id()
        if rid:
            t = simpledialog.askstring("Update", "العنوان الجديد:")
            if t:
                peer.db.execute("UPDATE res SET title=? WHERE id=?", (t, rid)); peer.db.commit()
                self.refresh_resources()

    # ---------- تبويب البحث ----------
    def build_search(self):
        f = self.tab_se
        bar = ttk.Frame(f); bar.pack(fill="x", padx=6, pady=6)
        self.kw, self.ttl = tk.StringVar(), tk.StringVar(value="2")
        ttk.Label(bar, text="Keyword").pack(side="left")
        ttk.Entry(bar, textvariable=self.kw, width=20).pack(side="left", padx=4)
        ttk.Label(bar, text="TTL").pack(side="left")
        ttk.Spinbox(bar, from_=0, to=10, textvariable=self.ttl, width=4).pack(side="left", padx=4)
        self.btn_search = ttk.Button(bar, text="Search", command=self.do_search)
        self.btn_search.pack(side="left", padx=4)
        self.par = tk.BooleanVar(value=peer.parallel)
        ttk.Checkbutton(bar, text="Parallel", variable=self.par,
                        command=lambda: setattr(peer, "parallel", self.par.get())).pack(side="left", padx=10)
        ttk.Button(bar, text="Download", command=self.do_download).pack(side="right", padx=4)

        cols = ("title", "filename", "owner", "address")
        self.tv_se = ttk.Treeview(f, columns=cols, show="headings", height=14)
        for c in cols:
            self.tv_se.heading(c, text=c); self.tv_se.column(c, width=170)
        self.tv_se.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    def do_search(self):
        try:
            ttl = int(self.ttl.get())
        except ValueError:
            return messagebox.showwarning("تنبيه", "TTL يجب أن يكون عددا")
        kw = self.kw.get()
        self.btn_search.config(state="disabled", text="جارٍ البحث (~2s)...")

        def work():
            peer.search(kw, ttl)                         # الدالة الأصلية (تطبع الإحصائيات في Log)
            self.after(0, self.show_results)
        threading.Thread(target=work, daemon=True).start()

    def show_results(self):
        self.tv_se.delete(*self.tv_se.get_children())
        for i, r in enumerate(peer.last):
            self.tv_se.insert("", "end", iid=str(i),
                              values=(r["title"], r["filename"], r["owner_id"],
                                      f"{r['owner_ip']}:{r['owner_port']}"))
        self.btn_search.config(state="normal", text="Search")

    def do_download(self):
        s = self.tv_se.selection()
        if not s:
            return messagebox.showinfo("تنبيه", "اختر نتيجة من الجدول")
        r = peer.last[int(s[0])]
        threading.Thread(target=peer.download, args=(r,), daemon=True).start()

    # ---------- تبويب الجيران ----------
    def build_neighbors(self):
        cols = ("id", "address", "status")
        self.tv_nb = ttk.Treeview(self.tab_nb, columns=cols, show="headings")
        for c in cols:
            self.tv_nb.heading(c, text=c); self.tv_nb.column(c, width=200)
        self.tv_nb.pack(fill="both", expand=True, padx=6, pady=6)

    def refresh_neighbors(self):
        self.tv_nb.delete(*self.tv_nb.get_children())
        for k, a in list(peer.peers.items()):
            self.tv_nb.insert("", "end", values=(k, f"{a[0]}:{a[1]}",
                                                 "UP" if peer.alive.get(k) else "DOWN"))
        self.after(2000, self.refresh_neighbors)

    # ---------- السجل ----------
    def poll_log(self):
        try:
            while True:
                line = logq.get_nowait()
                self.log.config(state="normal")
                self.log.insert("end", line + "\n")
                self.log.see("end")
                self.log.config(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self.poll_log)


if __name__ == "__main__":
    App().mainloop()
