# -*- coding: utf-8 -*-
"""BourseYar Windows desktop app. Python 3.10+, standard library only."""
import csv, json, math, os, threading, time, urllib.parse, urllib.request
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP = "بورس‌یار | BourseYar"
BG, PANEL, PANEL2 = "#071321", "#10243a", "#183650"
FG, MUTED, TEAL, GREEN, RED = "#f2f7fb", "#9db2c9", "#35d3be", "#36c98f", "#ff687d"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bourseyar_data.json")
MARKET_URL = "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch?market=0&industrialGroup=&paperTypes%5B0%5D=1&paperTypes%5B1%5D=2&paperTypes%5B2%5D=3&paperTypes%5B3%5D=4&paperTypes%5B4%5D=5&paperTypes%5B5%5D=6&paperTypes%5B6%5D=7&paperTypes%5B7%5D=8&paperTypes%5B8%5D=9&showTraded=false&withBestLimits=false&hEven=0&RefID=0"

def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 BourseYar/1.0","Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read().decode(res.headers.get_content_charset() or "utf-8", "replace")

def val(d, *keys):
    for k in keys:
        x=d.get(k)
        if x is None or x=="": continue
        try:
            n=float(str(x).replace(",",""))
            if math.isfinite(n): return n
        except (ValueError,TypeError): pass
    return None

def txt(d,*keys):
    for k in keys:
        x=d.get(k)
        if x is not None and str(x).strip() and str(x).lower()!="null": return str(x).strip()
    return None

def market_parse(raw):
    root=json.loads(raw); rows=root if isinstance(root,list) else None
    if rows is None and isinstance(root,dict):
        for k in ("marketWatch","marketwatch","closingPrice","closingPrices","data","instrument"):
            if isinstance(root.get(k),list): rows=root[k]; break
        if rows is None:
            rows=next((v for v in root.values() if isinstance(v,list)),None)
    if not isinstance(rows,list): raise ValueError("ساختار پاسخ بازار تغییر کرده یا شناخته نشد.")
    result=[]; seen=set()
    for d in rows:
        if not isinstance(d,dict): continue
        name=txt(d,"lVal18AFC","lva","symbol","instrumentName")
        kind=val(d,"yVal","yval")
        if not name or (kind is not None and int(kind)!=300): continue
        last=val(d,"pDrCotVal","pl","lastPrice","last","pdv")
        if not last or last<=0: continue
        close=val(d,"pClosing","pcl","closingPrice","close")
        prev=val(d,"priceYesterday","py")
        base=close or last
        change=(base-prev)*100/prev if prev and prev>0 else None
        volume=val(d,"qTotTran5J","tvol","volume","qtj")
        value=val(d,"qTotCap","tval","tradedValue","qtc")
        trades=val(d,"zTotTran","tno","tradeCount","ztt")
        ins=txt(d,"insCode","inscode","instrumentId","instrumentID")
        if ins:
            if ins in seen: continue
            seen.add(ins)
        result.append((name,last,close,change,volume,value,trades))
    return sorted(result,key=lambda x:x[5] or 0,reverse=True)

def fmt(x):
    if x is None: return "—"
    try:
        if not math.isfinite(float(x)): return "—"
        return f"{x:,.2f}".rstrip("0").rstrip(".")
    except (TypeError,ValueError): return str(x)

def ema(xs,n):
    if not xs:return []
    a=2/(n+1); out=[xs[0]]; cur=xs[0]
    for x in xs[1:]: cur=x*a+cur*(1-a); out.append(cur)
    return out

def rsi(xs,n=14):
    if len(xs)<=n:return None
    ds=[xs[i]-xs[i-1] for i in range(1,len(xs))]
    gains=sum(max(x,0) for x in ds[:n])/n; losses=sum(max(-x,0) for x in ds[:n])/n
    for x in ds[n:]:
        gains=(gains*(n-1)+max(x,0))/n; losses=(losses*(n-1)+max(-x,0))/n
    if gains==losses==0:return 50.0
    if losses==0:return 100.0
    if gains==0:return 0.0
    return 100-100/(1+gains/losses)

def load_candles(path):
    out=[]
    with open(path,encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames: raise ValueError("CSV سرستون ندارد.")
        for row in reader:
            r={str(k).strip().lower():v for k,v in row.items() if k}
            try:
                c={"date":r["date"],"open":float(r["open"]),"high":float(r["high"]),"low":float(r["low"]),"close":float(r["close"]),"volume":float(r["volume"])}
            except (KeyError,ValueError,TypeError): continue
            nums=[c[k] for k in ("open","high","low","close","volume")]
            if not all(math.isfinite(x) for x in nums) or min(nums[:4])<=0 or c["volume"]<0: continue
            if c["high"]<max(c["open"],c["close"],c["low"]) or c["low"]>min(c["open"],c["close"]): continue
            out.append(c)
    out.sort(key=lambda x:x["date"])
    if len(out)<50: raise ValueError(f"حداقل ۵۰ کندل معتبر لازم است؛ تعداد فعلی {len(out)}")
    if len({x["date"] for x in out})!=len(out): raise ValueError("تاریخ تکراری در CSV وجود دارد.")
    return out

def codal_search(symbol):
    if not symbol.strip(): raise ValueError("نام نماد را وارد کنید.")
    base="https://search.codal.ir/api/search/v2/q"; s=urllib.parse.quote(symbol.strip(),safe="")
    for url in (f"{base}?search={s}&PageNumber=1&PageSize=30",f"{base}?Symbol={s}&PageNumber=1&PageSize=30"):
        root=json.loads(get(url))
        rows=next((root[k] for k in ("Letters","letter","items","data") if isinstance(root,dict) and isinstance(root.get(k),list)),None)
        if rows is None: continue
        out=[]
        for d in rows:
            title=txt(d,"Title","title","LetterTitle","letterTitle")
            if not title: continue
            link=txt(d,"Url","url","HtmlUrl","htmlUrl","Link","link") or ""
            if link.startswith("/"): link="https://codal.ir"+link
            p=urllib.parse.urlparse(link)
            if p.scheme!="https" or not (p.hostname or "").lower().endswith("codal.ir"): link=""
            out.append((title,txt(d,"PublishDateTime","publishDateTime","SentDateTime","sentDateTime") or "—",link))
        return out
    return []

def read_store():
    try:
        with open(DATA,encoding="utf-8") as f: d=json.load(f)
        if isinstance(d,dict) and isinstance(d.get("transactions",[]),list): return d
    except (OSError,ValueError): pass
    return {"transactions":[]}

def ledger(txs):
    pos={}; realized=0
    for t in sorted(txs,key=lambda x:x["time"]):
        try:
            s=t["symbol"].strip().upper(); q=int(t["qty"]); p=int(t["price"]); fee=int(t["fee"])
            if not s or q<=0 or p<=0 or fee<0:return None
            a=pos.setdefault(s,{"qty":0,"cost":0,"realized":0}); gross=q*p
            if t["side"]=="BUY": a["qty"]+=q; a["cost"]+=gross+fee
            elif t["side"]=="SELL":
                if q>a["qty"] or fee>gross:return None
                cost=round(a["cost"]*q/a["qty"]); gain=gross-fee-cost
                a["qty"]-=q; a["cost"]-=cost; a["realized"]+=gain; realized+=gain
            else:return None
        except (KeyError,ValueError,TypeError,ZeroDivisionError): return None
    return {"positions":pos,"realized":realized}

class App:
    def __init__(self,root):
        self.root=root; root.title(APP); root.geometry("1250x780"); root.minsize(950,620); root.configure(bg=BG)
        self.data=read_store(); self.rows=[]; self.style(); self.shell(); self.market_page()
    def style(self):
        s=ttk.Style()
        try:s.theme_use("clam")
        except tk.TclError:pass
        s.configure("Treeview",background=PANEL,foreground=FG,fieldbackground=PANEL,rowheight=32,font=("Segoe UI",10))
        s.configure("Treeview.Heading",background=PANEL2,foreground=TEAL,font=("Segoe UI",10,"bold"),relief="flat")
        s.map("Treeview",background=[("selected","#24566a")])
    def shell(self):
        h=tk.Frame(self.root,bg="#0d2940",padx=20,pady=14); h.pack(fill="x",padx=14,pady=(14,8))
        tk.Label(h,text="◈  بورس‌یار",bg="#0d2940",fg=FG,font=("Segoe UI",22,"bold")).pack(side="right")
        tk.Label(h,text="نسخه ویندوز | Python",bg="#0d2940",fg=TEAL,font=("Segoe UI",10,"bold")).pack(side="left")
        n=tk.Frame(self.root,bg=BG); n.pack(fill="x",padx=14,pady=(0,8))
        for title,fn in [("بازار",self.market_page),("تحلیل تکنیکال",self.analysis_page),("کدال",self.codal_page),("سبد سهام",self.portfolio_page),("راهنما",self.help_page)]:
            tk.Button(n,text=title,command=fn,bg=PANEL2,fg=FG,activebackground="#24566a",activeforeground="white",relief="flat",padx=15,pady=9,font=("Segoe UI",10,"bold")).pack(side="right",padx=4)
        self.status=tk.StringVar(value="آماده")
        tk.Label(self.root,textvariable=self.status,bg=BG,fg=MUTED,anchor="e").pack(fill="x",padx=22,pady=4)
        self.body=tk.Frame(self.root,bg=BG); self.body.pack(fill="both",expand=True,padx=14,pady=(0,14))
    def clear(self):
        for w in self.body.winfo_children():w.destroy()
    def heading(self,title,sub=""):
        tk.Label(self.body,text=title,bg=BG,fg=FG,font=("Segoe UI",17,"bold")).pack(anchor="e",pady=(6,2))
        if sub:tk.Label(self.body,text=sub,bg=BG,fg=MUTED,font=("Segoe UI",9)).pack(anchor="e",pady=(0,10))
    def button(self,p,text,fn,color=TEAL,fg="#061521"):
        return tk.Button(p,text=text,command=fn,bg=color,fg=fg,relief="flat",padx=13,pady=8,font=("Segoe UI",9,"bold"),cursor="hand2")
    def market_page(self):
        self.clear(); self.heading("دیده‌بان بازار","اطلاعات از API عمومی TSETMC دریافت می‌شود و ممکن است گاهی در دسترس نباشد.")
        bar=tk.Frame(self.body,bg=BG);bar.pack(fill="x",pady=6)
        self.button(bar,"به‌روزرسانی بازار",self.refresh).pack(side="right")
        self.summary=tk.Label(bar,text="هنوز داده‌ای دریافت نشده است.",bg=BG,fg=MUTED);self.summary.pack(side="left",padx=12)
        cols=("symbol","last","close","change","volume","value","trades")
        self.tree=ttk.Treeview(self.body,columns=cols,show="headings")
        heads=("نماد","آخرین قیمت","قیمت پایانی","درصد تغییر","حجم","ارزش معاملات","تعداد معاملات")
        widths=(130,120,120,105,145,155,120)
        for c,h,w in zip(cols,heads,widths):self.tree.heading(c,text=h);self.tree.column(c,width=w,anchor="center")
        self.tree.pack(fill="both",expand=True)
        self.tree.tag_configure("up",foreground=GREEN);self.tree.tag_configure("down",foreground=RED)
        if self.rows:self.render_market()
    def refresh(self):
        self.status.set("در حال دریافت بازار…")
        def work():
            try:r=market_parse(get(MARKET_URL));self.root.after(0,lambda:self.market_done(r,None))
            except Exception as e:self.root.after(0,lambda m=str(e):self.market_done([],m))
        threading.Thread(target=work,daemon=True).start()
    def market_done(self,rows,error):
        if error: self.status.set("خطای دریافت");messagebox.showerror("دریافت بازار",error);return
        self.rows=rows;self.render_market();self.summary.config(text=f"{len(rows):,} نماد معتبر")
        self.status.set("به‌روزرسانی: "+time.strftime("%H:%M:%S"))
    def render_market(self):
        self.tree.delete(*self.tree.get_children())
        for r in self.rows:
            tag="up" if r[3] and r[3]>0 else "down" if r[3] and r[3]<0 else ""
            self.tree.insert("","end",values=(r[0],fmt(r[1]),fmt(r[2]),"—" if r[3] is None else f"{r[3]:+.2f}%",fmt(r[4]),fmt(r[5]),fmt(r[6])),tags=(tag,))
    def analysis_page(self):
        self.clear();self.heading("تحلیل تکنیکال","CSV با ستون‌های date, open, high, low, close, volume؛ حداقل ۵۰ کندل معتبر.")
        bar=tk.Frame(self.body,bg=BG);bar.pack(fill="x",pady=8)
        tk.Label(bar,text="نماد:",bg=BG,fg=FG).pack(side="right")
        self.symbol=tk.Entry(bar,justify="right",width=18);self.symbol.pack(side="right",padx=8)
        self.button(bar,"انتخاب CSV و تحلیل",self.choose_csv).pack(side="right")
        self.output=tk.Text(self.body,bg=PANEL,fg=FG,insertbackground=FG,wrap="word",font=("Segoe UI",11),padx=14,pady=12,relief="flat")
        self.output.pack(fill="both",expand=True);self.output.insert("end","برای تحلیل، فایل CSV تاریخچه روزانه را انتخاب کنید.")
    def choose_csv(self):
        p=filedialog.askopenfilename(filetypes=[("CSV","*.csv")])
        if not p:return
        try:
            cs=load_candles(p); closes=[x["close"] for x in cs]; e20=ema(closes,20)[-1];e50=ema(closes,50)[-1]
            rv=rsi(closes); macd=ema(closes,12)[-1]-ema(closes,26)[-1]
            signal=ema([a-b for a,b in zip(ema(closes,12),ema(closes,26))],9)[-1]
            support=min(x["low"] for x in cs[-20:]);res=max(x["high"] for x in cs[-20:])
            score=50+(10 if closes[-1]>e20 else -8)+(8 if e20>e50 else -5)+(8 if macd>signal else -6)
            if rv is not None:score+=8 if 45<=rv<=65 else -10 if rv>75 else 0
            txtout=(f"نماد: {self.symbol.get().strip() or os.path.basename(p)}\nتعداد کندل: {len(cs)}\nآخرین قیمت: {fmt(closes[-1])}\n"
                    f"روند: {'صعودی' if closes[-1]>e20 and e20>e50 else 'نزولی' if closes[-1]<e20 else 'خنثی'}\n"
                    f"امتیاز تکنیکال نمونه: {max(0,min(100,score))}/100\nRSI(14): {fmt(rv)}\nEMA20: {fmt(e20)}\nEMA50: {fmt(e50)}\n"
                    f"MACD: {fmt(macd)}\nخط سیگنال: {fmt(signal)}\nحمایت تقریبی ۲۰ روز: {fmt(support)}\nمقاومت تقریبی ۲۰ روز: {fmt(res)}\n\n"
                    "هشدار: شاخص‌ها ابزار کمکی‌اند؛ داده ورودی باید معتبر و تعدیل‌شده باشد. این برنامه توصیه خرید یا فروش نیست.")
            self.output.delete("1.0","end");self.output.insert("end",txtout);self.status.set("تحلیل انجام شد.")
        except Exception as e:messagebox.showerror("تحلیل",str(e))
    def codal_page(self):
        self.clear();self.heading("اطلاعیه‌های کدال","جستجوی اطلاعیه‌ها از سرویس عمومی کدال.")
        bar=tk.Frame(self.body,bg=BG);bar.pack(fill="x",pady=8)
        tk.Label(bar,text="نماد:",bg=BG,fg=FG).pack(side="right")
        self.csymbol=tk.Entry(bar,justify="right",width=18);self.csymbol.pack(side="right",padx=8)
        self.button(bar,"جستجو",self.search_codal).pack(side="right")
        self.coutput=tk.Text(self.body,bg=PANEL,fg=FG,wrap="word",font=("Segoe UI",10),padx=12,pady=12,relief="flat")
        self.coutput.pack(fill="both",expand=True);self.coutput.insert("end","نماد را وارد کنید.")
    def search_codal(self):
        symbol=self.csymbol.get().strip();self.status.set("در حال جستجو…")
        def work():
            try:r=codal_search(symbol);self.root.after(0,lambda:self.codal_done(r,None))
            except Exception as e:self.root.after(0,lambda m=str(e):self.codal_done([],m))
        threading.Thread(target=work,daemon=True).start()
    def codal_done(self,rows,error):
        if error:messagebox.showerror("کدال",error);self.status.set("جستجو ناموفق");return
        self.coutput.delete("1.0","end")
        for i,(title,date,url) in enumerate(rows,1):self.coutput.insert("end",f"{i}. {title}\nتاریخ: {date}\n{url}\n\n")
        if not rows:self.coutput.insert("end","اطلاعیه‌ای یافت نشد.")
        self.status.set(f"{len(rows)} اطلاعیه")
    def portfolio_page(self):
        self.clear();self.heading("سبد سهام","معاملات در فایل محلی bourseyar_data.json ذخیره می‌شوند.")
        form=tk.Frame(self.body,bg=PANEL,padx=10,pady=10);form.pack(fill="x",pady=8)
        self.fields={}
        for name,label in (("symbol","نماد"),("qty","تعداد"),("price","قیمت واحد"),("fee","کارمزد")):
            tk.Label(form,text=label,bg=PANEL,fg=FG).pack(side="right",padx=4)
            e=tk.Entry(form,width=11,justify="right");e.pack(side="right",padx=4);self.fields[name]=e
        self.fields["fee"].insert(0,"0")
        self.button(form,"ثبت خرید",lambda:self.add_tx("BUY"),GREEN).pack(side="right",padx=5)
        self.button(form,"ثبت فروش",lambda:self.add_tx("SELL"),RED,"white").pack(side="right",padx=5)
        self.ptree=ttk.Treeview(self.body,columns=("s","q","avg","cost","real"),show="headings")
        for c,h in zip(("s","q","avg","cost","real"),("نماد","تعداد مانده","میانگین خرید","ارزش مانده","سود/زیان تحقق‌یافته")):self.ptree.heading(c,text=h);self.ptree.column(c,anchor="center",width=180)
        self.ptree.pack(fill="both",expand=True,pady=8)
        self.psummary=tk.Label(self.body,text="",bg=BG,fg=TEAL,font=("Segoe UI",11,"bold"));self.psummary.pack(anchor="e")
        self.render_portfolio()
    def add_tx(self,side):
        try:
            f=self.fields;s=f["symbol"].get().strip().upper();q=int(f["qty"].get());p=int(f["price"].get());fee=int(f["fee"].get() or "0")
            tx={"time":time.time_ns(),"symbol":s,"qty":q,"price":p,"fee":fee,"side":side}
            candidate=self.data["transactions"]+[tx]
            if not s or q<=0 or p<=0 or fee<0 or ledger(candidate) is None:raise ValueError("اطلاعات نامعتبر یا فروش بیش از موجودی است.")
            self.data["transactions"]=candidate;tmp=DATA+".tmp"
            with open(tmp,"w",encoding="utf-8") as f0:json.dump(self.data,f0,ensure_ascii=False,indent=2)
            os.replace(tmp,DATA);self.render_portfolio();self.status.set("معامله ذخیره شد.")
        except Exception as e:messagebox.showerror("ثبت معامله",str(e))
    def render_portfolio(self):
        result=ledger(self.data.get("transactions",[]));self.ptree.delete(*self.ptree.get_children())
        if result is None:self.psummary.config(text="دفتر معاملات نامعتبر است.");return
        for s,p in sorted(result["positions"].items()):
            if p["qty"]:self.ptree.insert("","end",values=(s,fmt(p["qty"]),fmt(round(p["cost"]/p["qty"])),fmt(p["cost"]),fmt(p["realized"])))
        self.psummary.config(text="سود/زیان تحقق‌یافته: "+fmt(result["realized"]))
    def help_page(self):
        self.clear();self.heading("راهنما و محدودیت‌ها")
        t=tk.Text(self.body,bg=PANEL,fg=FG,wrap="word",font=("Segoe UI",11),padx=18,pady=18,relief="flat");t.pack(fill="both",expand=True)
        t.insert("end","این نسخه فقط ویندوز و Python است و هیچ وابستگی اندروید یا Gradle ندارد.\n\nبازار: دریافت snapshot عمومی TSETMC.\nتحلیل: RSI، EMA، MACD و حمایت/مقاومت ساده بر پایه CSV.\nکدال: جستجوی اطلاعیه‌ها.\nسبد: دفتر خرید و فروش با لحاظ کارمزد و ذخیره محلی.\n\nمحدودیت: APIهای عمومی ممکن است تغییر کنند یا در برخی شبکه‌ها پاسخ ندهند. دریافت خودکار تاریخچه، صورت‌های مالی کامل، جریان پول پیشرفته و بک‌تست در این نسخه وجود ندارد. خروجی‌ها توصیه سرمایه‌گذاری نیستند.")
        t.config(state="disabled")

def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
